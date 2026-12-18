# Design guards for the MAIN Trading Brain page (offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "static", "brain_v4.html")
class TestDesignGuards(unittest.TestCase):
    def test_main_uses_real_api(self):
        self.assertTrue(os.path.exists(P))
        s = open(P, encoding="utf-8").read()
        self.assertIn("/api/v4/brain/decisions", s)
        self.assertIn("/api/v4/system/status", s)
    def test_no_fake_or_live_controls(self):
        s = open(P, encoding="utf-8").read().upper()
        self.assertNotIn("EXECUTE TRADE", s)
        for fake in ("ALPHA_01", "BETA_SCALPER", "GAMMA_MOMENTUM", "DELTA_ARB"):
            self.assertNotIn(fake, s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
