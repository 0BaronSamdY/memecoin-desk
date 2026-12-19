# Security sprint 1 guards (source-level, offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestSecurity1(unittest.TestCase):
    def test_no_weak_secret_fallback(self):
        s = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
        self.assertNotIn("fallback-secret-key-change-me", s)
        self.assertIn("ephemeral key", s)
    def test_v4_csrf_present(self):
        s = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("/csrf-token", s)
        self.assertIn("X-V4-CSRF", s)
    def test_ui_sends_csrf(self):
        s = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        self.assertIn("X-V4-CSRF", s)
        self.assertIn("/api/v4/csrf-token", s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
