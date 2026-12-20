# Monitoring digest tests (offline, temp dir).
import os, tempfile, unittest
from learning import digest

class TestDigest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._d = digest.DAILY; self._m = digest.MON_DIR
        digest.MON_DIR = self.tmp.name
        digest.DAILY = os.path.join(self.tmp.name, "daily_log.jsonl")
    def tearDown(self):
        digest.DAILY = self._d; digest.MON_DIR = self._m
        self.tmp.cleanup()
    def test_daily_appends_once_per_date(self):
        r1 = digest.daily()
        r2 = digest.daily()
        self.assertEqual(r1["date"], r2["date"])
        with open(digest.DAILY, encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().strip().splitlines()), 1)
        self.assertIn("paper", r1)
        self.assertIn("by_status", r1)
    def test_daily_force_appends_second(self):
        digest.daily()
        digest.daily(force=True)
        with open(digest.DAILY, encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().strip().splitlines()), 2)

if __name__ == "__main__":
    unittest.main()
