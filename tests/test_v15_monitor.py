# Monitor tab guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestMonitorUi(unittest.TestCase):
    def test_ui_and_api(self):
        h = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        for frag in ('data-tab="monitor"', "/api/v4/monitoring/daily", "monChart"):
            self.assertIn(frag, h)
        a = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("/monitoring/daily", a)
if __name__ == "__main__":
    unittest.main()
