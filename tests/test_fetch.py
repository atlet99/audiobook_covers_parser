import threading
import time
import unittest

from covers.fetch import Fetcher, RateLimiter


class RateLimiterTest(unittest.TestCase):
    def test_global_interval_across_threads(self):
        limiter = RateLimiter(0.02)
        start = time.monotonic()
        threads = [threading.Thread(target=limiter.wait) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        # 5 slots spaced 20ms apart -> at least 80ms wall time
        self.assertGreaterEqual(time.monotonic() - start, 0.08)


class FetcherTest(unittest.TestCase):
    def test_404_is_not_retried(self):
        class FakeResponse:
            status_code = 404
            text = "gone"

            def __init__(self):
                self.headers = {}

        class FakeSession:
            calls = 0

            def get(self, url, timeout):
                FakeSession.calls += 1
                return FakeResponse()

        fetcher = Fetcher(delay=0)
        fetcher._local.session = FakeSession()
        self.assertIsNone(fetcher.get("https://x.test/tail"))
        self.assertEqual(FakeSession.calls, 1)
        self.assertEqual(fetcher.failures, 0)

    def test_js_cookie_challenge_is_solved(self):
        class FakeCookies:
            def __init__(self):
                self.jar = {}

            def set(self, name, value):
                self.jar[name] = value

        class FakeResponse:
            status_code = 200

            def __init__(self, text):
                self.text = text
                self.headers = {}

        class FakeSession:
            def __init__(self):
                self.cookies = FakeCookies()
                self.calls = []

            def get(self, url, timeout):
                self.calls.append(url)
                if self.cookies.jar.get("beget") == "begetok":
                    return FakeResponse("real page")
                return FakeResponse(
                    "<script>document.cookie='beget=begetok';location.reload();</script>"
                )

        fetcher = Fetcher(delay=0)
        fetcher._local.session = FakeSession()
        self.assertEqual(fetcher.get("https://x.test/"), "real page")

    def test_bgate_challenge_is_solved(self):
        class FakeResponse:
            status_code = 200

            def __init__(self, text):
                self.text = text
                self.headers = {}

        class FakeSession:
            def __init__(self):
                self.opened = False
                self.gate_url = None

            def get(self, url, timeout):
                if "__bgate.gif" in url:
                    self.opened = True
                    self.gate_url = url
                    return FakeResponse("gif")
                if self.opened:
                    return FakeResponse("real page")
                return FakeResponse('<script>var m="00",x="0f"; "__bgate.gif"</script>')

        fetcher = Fetcher(delay=0)
        fetcher._local.session = FakeSession()
        self.assertEqual(fetcher.get("https://x.test/p/1/"), "real page")
        self.assertIn("k=0f", fetcher._local.session.gate_url)


if __name__ == "__main__":
    unittest.main()
