# Sprint 2 UI — additive static page checks (offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestBrainUi(unittest.TestCase):
    def test_page_exists_and_uses_api(self):
        p = os.path.join(ROOT, "static", "brain_v4.html")
        self.assertTrue(os.path.exists(p))
        s = open(p, encoding="utf-8").read()
        self.assertIn("/api/v4/brain/decisions", s)
        self.assertIn("/api/v4/system/status", s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
