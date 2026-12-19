# Security 2 guards (source-level, offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()
class TestSecurity2(unittest.TestCase):
    def test_no_removed_admin_fallback(self):
        s = rd("app.py")
        self.assertNotIn("'REMOVED'", s)
        self.assertIn("fail-closed", s)
    def test_csrf_wired(self):
        s = rd("app.py")
        self.assertIn("_inject_csrf", s)
        self.assertIn("SESSION_COOKIE_SAMESITE", s)
        self.assertIn("csrf_token", s)
    def test_forms_have_token(self):
        for t in ("templates/login.html", "templates/register.html"):
            self.assertIn('name="csrf_token"', rd(t))
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
