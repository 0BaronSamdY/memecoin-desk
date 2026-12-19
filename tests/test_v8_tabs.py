# Tabbed UI guards (offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "static", "brain_v4.html")
class TestTabbedUi(unittest.TestCase):
    def test_tabs_and_api(self):
        with open(P, encoding="utf-8") as fh:
            s = fh.read()
        self.assertIn('role="tablist"', s)
        self.assertIn('data-tab="dash"', s)
        self.assertIn('data-tab="dec"', s)
        self.assertIn("/api/v4/brain/decisions", s)
        self.assertIn("/api/v4/csrf-token", s)
    def test_backup_exists(self):
        self.assertTrue(os.path.exists(os.path.join(ROOT, "static", "brain_v4.scroll.bak")))
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
