#!/usr/bin/env python3
# Swap Neon Aurora preview into the main page WITH backup. Idempotent.
import os, sys, shutil, subprocess

NEON = os.path.join("static", "brain_v4_neon.html")
MAIN = os.path.join("static", "brain_v4.html")
BAK  = os.path.join("static", "brain_v4.simple.html")

DESIGN_TEST = '''# Design guards for the MAIN Trading Brain page (offline).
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
'''

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    os.makedirs("static", exist_ok=True)
    if os.path.exists(NEON):
        if not os.path.exists(BAK):
            shutil.copyfile(MAIN, BAK)
            print("backup:", MAIN, "->", BAK)
        else:
            print("backup already exists:", BAK)
        shutil.copyfile(NEON, MAIN)
        print("swapped:", NEON, "->", MAIN)
        os.remove(NEON)
        print("removed preview:", NEON)
    else:
        print("preview not found; assuming already swapped")
        if not os.path.exists(BAK):
            print("WARN: no backup present")
    # repoint design guards to the MAIN page
    open(os.path.join("tests", "test_v4_neon.py"), "w", encoding="utf-8").write(DESIGN_TEST)
    print("updated: tests/test_v4_neon.py (now guards main page)")
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
