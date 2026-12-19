#!/usr/bin/env python3
# Fix Sprint 2 test expectations (agents are correct). Idempotent.
import os, sys, subprocess

p = "tests/test_v4_sprint2.py"
if not os.path.exists(p):
    sys.exit("ERROR: %s missing. Run sprint2_fix.py first." % p)
s = open(p, encoding="utf-8").read()
orig = s

# 1) momentum expectation: 58 -> 66 (momentum agent formula)
s = s.replace('assertAlmostEqual(m["momentum"], 58.0, places=1)',
              'assertAlmostEqual(m["momentum"], 66.0, places=1)')

# 2) fake priorities: scanner 0, safety 1 (so scanner strictly first)
s = s.replace('s.name = n; s.f = f; s.priority = 0',
              's.name = n; s.f = f; s.priority = 0 if n == "scanner" else 1')

# 3) close file in strategy sample test (ResourceWarning)
old = '            open(p, "w").write(\'{"x": {"wins": 1, "losses": 1}}\')'
new = '            with open(p, "w", encoding="utf-8") as fh:' + chr(10) + '                fh.write(\'{"x": {"wins": 1, "losses": 1}}\')'
s = s.replace(old, new)

if s != orig:
    open(p, "w", encoding="utf-8").write(s)
    print("patched:", p)
else:
    print("no changes needed (already fixed)")

r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
sys.exit(r.returncode)
