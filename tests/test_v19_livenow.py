# Live-now panel guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestLiveNow(unittest.TestCase):
    def test_panel_and_api(self):
        h = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        self.assertIn('id="monNow"', h)
        self.assertIn("/api/v4/paper/summary", h)
        a = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("/paper/summary", a)
if __name__ == "__main__":
    unittest.main()
