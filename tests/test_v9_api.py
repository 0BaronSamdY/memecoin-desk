# API expansion guards (source-level, offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestApiExpand(unittest.TestCase):
    def test_endpoints_present(self):
        s = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        for frag in ("/scanner/run", "/scanner/tokens", "/learning/report", "/learning/evaluate",
                     "/strategies", "/strategies/backtest", "/strategies/approve", "/strategies/rollback",
                     "_require_csrf"):
            self.assertIn(frag, s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
