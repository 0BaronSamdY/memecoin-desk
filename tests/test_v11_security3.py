# Security 3 guards (source-level + hash audit, offline).
import json, os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()
class TestSecurity3(unittest.TestCase):
    def test_rate_limit_and_session(self):
        s = rd("app.py")
        self.assertIn("_auth_rate_ok", s)
        self.assertIn("_session_life", s)
        self.assertIn("PERMANENT_SESSION_LIFETIME", s)
    def test_v4_error_handler(self):
        s = rd("api_v4.py")
        self.assertIn("errorhandler(Exception)", s)
        self.assertIn("HTTPException", s)
    def test_passwords_hashed(self):
        p = os.path.join(ROOT, "users.json")
        if not os.path.exists(p):
            self.skipTest("users.json absent")
        with open(p, encoding="utf-8") as fh:
            users = json.load(fh)
        for name, val in users.items():
            self.assertIsInstance(val, str)
            self.assertIn("$", val, "plaintext password for %s" % name)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
