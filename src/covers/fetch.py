import random
import re
import sys
import threading
import time
from collections import deque
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from itertools import islice, pairwise
from urllib.parse import urljoin

from curl_cffi import requests


def _is_challenge(text: str) -> bool:
    head = text[:4000]
    return (
        "challenges.cloudflare.com" in head
        or "_cf_chl_opt" in head
        or "Just a moment" in head[:600]
    )


def _find_checkbox(png: bytes) -> tuple[int, int, int] | None:
    # The Turnstile widget (bordered box, checkbox at its left) is unreachable
    # via DOM; locate its border lines in a screenshot instead.
    try:
        import io

        from PIL import Image
    except ImportError:
        return None
    im = Image.open(io.BytesIO(png)).convert("L")
    width, height = im.size
    px = im.load()
    bg = px[5, 5]  # widget border is near-bg gray on either color scheme
    rows: list[tuple[int, int]] = []
    for y in range(height):
        run = best = start = best_start = 0
        for x in range(width):
            if abs(px[x, y] - bg) > 25:
                if run == 0:
                    start = x
                run += 1
                if run > best:
                    best, best_start = run, start
            else:
                run = 0
        if best >= 200:
            rows.append((y, best_start))
    for (y0, x0), (y1, _) in pairwise(rows):
        if 40 <= y1 - y0 <= 120:
            return x0 + 26, (y0 + y1) // 2, width
    return None


def _human_click(page, x: float, y: float) -> None:
    # ponytail: a straight teleport-then-click reads as synthetic; ease there
    # in jittered steps and press like a person (down, tiny pause, up)
    steps = 18
    start_x, start_y = random.randint(60, 300), random.randint(60, 300)
    for i in range(1, steps + 1):
        t = i / steps
        page.mouse.move(
            start_x + (x - start_x) * t + random.uniform(-6, 6),
            start_y + (y - start_y) * t + random.uniform(-6, 6),
        )
        page.wait_for_timeout(25)
    page.wait_for_timeout(random.randint(250, 600))
    page.mouse.down()
    page.wait_for_timeout(random.randint(80, 200))
    page.mouse.up()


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
        # one browser at a time: two Firefoxes side by side blow the memory cap
        self._browser_lock = threading.Lock()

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
                if not browser_tried and _is_challenge(response.text):
                    # some egress IPs get a soft 200 interstitial instead of 403
                    browser_tried = True
                    html, cookies = self._browser(url)
                    self._plant(cookies)
                    if html and not _is_challenge(html):
                        return html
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
                html, cookies = self._browser(url)
                self._plant(cookies)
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

    def _plant(self, cookies: list[dict]) -> None:
        # a solved challenge (cf_clearance, bgate) rides the plain session
        # afterwards, so later pages skip the browser
        for cookie in cookies:
            self.session.cookies.set(
                cookie["name"], cookie["value"], domain=cookie.get("domain") or None
            )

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

    def _browser(self, url: str) -> tuple[str | None, list[dict]]:
        with self._browser_lock:
            return self._browser_locked(url)

    def _browser_locked(self, url: str) -> tuple[str | None, list[dict]]:
        try:
            from camoufox.pkgman import camoufox_path

            # raises CamoufoxNotInstalled without downloading the ~1.3GB build
            camoufox_path(download_if_missing=False)
            from camoufox.sync_api import Camoufox

            # Cloudflare's interactive challenge only clears in a headed window:
            # an Xvfb virtual display on the server, the real display elsewhere
            headed = "virtual" if sys.platform.startswith("linux") else False
            with Camoufox(headless=headed, humanize=True, i_know_what_im_doing=True) as browser:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                clicks = 0
                for _ in range(50):
                    try:
                        title = page.title().lower()
                        if "moment" not in title and "момент" not in title:
                            break
                        # the widget lives in a closed shadow root / churning
                        # frame: no DOM selector reaches it, pixels do
                        shot = _find_checkbox(page.screenshot())
                        if shot and clicks < 5:
                            scale = page.evaluate("window.innerWidth") / shot[2]
                            clicks += 1
                            _human_click(page, shot[0] * scale, shot[1] * scale)
                        else:
                            page.mouse.move(random.randint(80, 900), random.randint(80, 600))
                    except Exception:  # noqa: BLE001 - page churning under the challenge
                        pass
                    page.wait_for_timeout(3000)
                btn = page.query_selector("#bgc")
                if btn:
                    btn.click()
                    page.wait_for_timeout(5000)
                for _ in range(5):
                    try:
                        return page.content(), page.context.cookies()
                    except Exception:  # noqa: BLE001 - still navigating after the gate
                        page.wait_for_timeout(2000)
                return None, []
        except Exception as error:  # noqa: BLE001
            print(f"browser {url}: {error}", file=sys.stderr)
            return None, []
