# Autonomy loop tests (offline, injected deps).
import os, tempfile, types, unittest
from brain4 import autonomy

def _dec():
    return types.SimpleNamespace(agent_findings=[{"agent": "scanner",
        "scores": {"price_usd": 1.0, "liquidity_usd": 100000}}])

class FakePf:
    def __init__(s):
        s.opens = 0
    def open_position(s, d, price, liq, price_ts=None):
        s.opens += 1
        return {"ok": True}

class TestAutonomy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._log = autonomy.LOG
        autonomy.LOG = os.path.join(self.tmp.name, "a.jsonl")
    def tearDown(self):
        autonomy.LOG = self._log
        self.tmp.cleanup()
    def test_readiness_not_met_early(self):
        r = autonomy.readiness([], {"summary": {"evaluated": 5, "win_rate": 0.9}})
        self.assertFalse(r["met"])
    def test_readiness_met(self):
        rows = [{"date": "d%d" % i, "paper": {"max_drawdown_pct": 5}} for i in range(30)]
        rep = {"summary": {"evaluated": 40, "win_rate": 0.6}}
        r = autonomy.readiness(rows, rep)
        self.assertTrue(r["met"])
    def test_main_refuses_without_flag(self):
        self.assertEqual(autonomy.main([]), 2)
    def test_cycle_injected(self):
        pf = FakePf()
        c = autonomy.cycle(scan_fn=lambda lim: [_dec()], portfolio=pf,
                           refresh_fn=lambda p: ({}, [], 1000.0),
                           evaluate_fn=lambda: None, digest_fn=lambda: {"date": "x"})
        self.assertEqual(c["opened"], 1)
        self.assertEqual(c["closed"], 0)
        with open(autonomy.LOG, encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().strip().splitlines()), 1)

if __name__ == "__main__":
    unittest.main()
