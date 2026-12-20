# Live tab + stop endpoints guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestLiveUi(unittest.TestCase):
    def test_ui_live_tab(self):
        s = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        for frag in ('data-tab="live"', "/api/v4/live/preview", "/api/v4/live/stop", "hard-disabled"):
            self.assertIn(frag, s)
    def test_api_stop(self):
        s = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("/live/stop", s)
        self.assertIn("/live/reset_stop", s)
if __name__ == "__main__":
    unittest.main()
