import threading
import time
import unittest

from covers.fetch import RateLimiter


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


if __name__ == "__main__":
    unittest.main()
