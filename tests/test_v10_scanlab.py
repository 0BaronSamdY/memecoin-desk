# Scanner/Lab tabs guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "static", "brain_v4.html")
class TestScanLabTabs(unittest.TestCase):
    def test_tabs_and_endpoints(self):
        with open(P, encoding="utf-8") as fh:
            s = fh.read()
        for frag in ('data-tab="scan"', 'data-tab="lab"', "/api/v4/scanner/run",
                     "/api/v4/learning/report", "/api/v4/strategies", "csrfPost"):
            self.assertIn(frag, s)
    def test_backup_exists(self):
        self.assertTrue(os.path.exists(os.path.join(ROOT, "static", "brain_v4.tabs.bak")))
if __name__ == "__main__":
    unittest.main()
