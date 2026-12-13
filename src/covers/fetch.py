import random
import re
import sys
import threading
import time
from collections import deque
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from itertools import islice
from urllib.parse import urljoin

from curl_cffi import requests


class RateLimiter:
    # Global minimum interval between request starts across all threads.
    def __init__(self, interval: float, jitter: float = 0.25):
        self.interval = max(interval, 0.0)
        self.jitter = jitter
        self._next_slot = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            slot = max(time.monotonic(), self._next_slot)
            self._next_slot = slot + self.interval * (1.0 + random.uniform(0.0, self.jitter))
        time.sleep(max(0.0, slot - time.monotonic()))


class Fetcher:
    def __init__(self, delay: float = 1.0, workers: int = 1):
        self.limiter = RateLimiter(delay)
        self.workers = max(1, workers)
        self.failures = 0
        self._local = threading.local()

    @property
    def session(self) -> requests.Session:
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session(impersonate="chrome")
        return self._local.session

    def get(self, url: str, retries: int = 3) -> str | None:
        browser_tried = False
        solved = False
        for attempt in range(retries):
            self.limiter.wait()
            try:
                response = self.session.get(url, timeout=30)
            except Exception as error:  # noqa: BLE001
                print(f"fetch {url}: {error}", file=sys.stderr)
                # stale keep-alive connections stall; retry on a fresh session
                self._local.session = requests.Session(impersonate="chrome")
                time.sleep(self.limiter.interval * (attempt + 1))
                continue
            if response.status_code == 200:
                if not solved and self._solve_js(url, response.text):
                    solved = True
                    continue
                return response.text
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After") or ""
                pause = (
                    float(retry_after)
                    if retry_after.isdigit()
                    else self.limiter.interval * 2 ** (attempt + 1)
                )
                print(f"rate limited on {url}, sleeping {pause:.1f}s", file=sys.stderr)
                time.sleep(pause)
                continue
            if response.status_code in {404, 410}:
                return None  # gone: a listing tail, retrying wastes requests
            if response.status_code in {403, 503} and not browser_tried:
                # a browser launch is expensive; one attempt per url is enough
                browser_tried = True
                html = self._browser(url)
                if html:
                    return html
            time.sleep(self.limiter.interval * (attempt + 1))
        print(f"fetch {url}: giving up", file=sys.stderr)
        self.failures += 1
        return None

    def many(self, urls: Iterable[str]) -> Iterator[tuple[str, str | None]]:
        if self.workers == 1:
            for url in urls:
                yield url, self.get(url)
            return
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            window: deque[tuple[str, Future[str | None]]] = deque()
            items = iter(urls)
            for url in islice(items, self.workers * 2):
                window.append((url, pool.submit(self.get, url)))
            while window:
                url, future = window.popleft()
                next_url = next(items, None)
                if next_url is not None:
                    window.append((next_url, pool.submit(self.get, next_url)))
                yield url, future.result()

    def _solve_js(self, url: str, text: str) -> bool:
        # ponytail: two JS gates solved over plain HTTP, no browser needed: a page
        # that sets document.cookie and reloads, and the __bgate "click" gate whose
        # token is the hex-xor of two strings embedded in the page
        try:
            cookie = re.search(r"document\.cookie\s*=\s*'([^=;']+)=([^']+)'", text)
            if cookie:
                self.session.cookies.set(cookie.group(1), cookie.group(2))
                return True
            gate = re.search(r'm="([0-9a-f]+)",\s*x="([0-9a-f]+)"', text)
            if gate and "__bgate.gif" in text:
                left, right = gate.groups()
                token = "".join(
                    format(int(a, 16) ^ int(b, 16), "x") for a, b in zip(left, right, strict=True)
                )
                self.session.get(urljoin(url, f"/__bgate.gif?k={token}"), timeout=30)
                return True
        except Exception as error:  # noqa: BLE001
            print(f"js challenge {url}: {error}", file=sys.stderr)
        return False

    @staticmethod
    def _browser(url: str) -> str | None:
        try:
            from camoufox.pkgman import camoufox_path

            # raises CamoufoxNotInstalled without downloading the ~1.3GB build
            camoufox_path(download_if_missing=False)
            from camoufox.sync_api import Camoufox

            with Camoufox(headless=True) as browser:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                return page.content()
        except Exception as error:  # noqa: BLE001
            print(f"browser {url}: {error}", file=sys.stderr)
            return None
