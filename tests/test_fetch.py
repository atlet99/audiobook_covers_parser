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


if __name__ == "__main__":
    unittest.main()
