import sys
import threading
import time
from collections import deque
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from itertools import islice

from curl_cffi import requests


class Fetcher:
    def __init__(self, delay: float = 1.0, workers: int = 1):
        self.delay = delay
        self.workers = max(1, workers)
        self._local = threading.local()

    @property
    def session(self) -> requests.Session:
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session(impersonate="chrome")
        return self._local.session

    def get(self, url: str, retries: int = 3) -> str | None:
        for attempt in range(retries):
            try:
                response = self.session.get(url, timeout=30)
                if response.status_code == 200:
                    time.sleep(self.delay)
                    return response.text
                if response.status_code in {403, 429, 503}:
                    html = self._browser(url)
                    if html:
                        time.sleep(self.delay)
                        return html
            except Exception as error:  # noqa: BLE001
                print(f"fetch {url}: {error}", file=sys.stderr)
            time.sleep(self.delay * (attempt + 1))
        print(f"fetch {url}: giving up", file=sys.stderr)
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

    @staticmethod
    def _browser(url: str) -> str | None:
        try:
            from camoufox.sync_api import Camoufox

            with Camoufox(headless=True) as browser:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                return page.content()
        except Exception as error:  # noqa: BLE001
            print(f"browser {url}: {error}", file=sys.stderr)
            return None
