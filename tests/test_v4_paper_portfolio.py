# Sprint 4B — paper portfolio tests (offline, temp files).
import os, tempfile, time, types, unittest
from execution.paper_portfolio import PaperPortfolio

def dec(gate="PASS", decision="BUY_CANDIDATE", token="T1", symbol="TEST"):
    return types.SimpleNamespace(risk_gate=gate, decision=decision, token_address=token, symbol=symbol)

def mk(tmp, **kw):
    return PaperPortfolio(state_path=os.path.join(tmp.name, "s.json"), trades_path=os.path.join(tmp.name, "t.jsonl"), **kw)

class TestPaperPortfolio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
    def tearDown(self):
        self.tmp.cleanup()
    def test_open_eligible(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        self.assertTrue(r["ok"])
        self.assertEqual(len(pf.state["positions"]), 1)
        self.assertLess(pf.state["cash"], pf.state["balance_initial"])
    def test_gate_block_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(gate="BLOCK"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "gate_not_pass")
    def test_not_buy_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(decision="WATCH"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "not_buy_decision")
    def test_stale_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time() - 9999)
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "stale_price")
    def test_max_positions(self):
        pf = mk(self.tmp, max_positions=1)
        pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        r = pf.open_position(dec(token="T2"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "max_positions")
    def test_close_profit(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        pid = r["position"]["id"]
        c = pf.close_position(pid, 1.5, "manual")
        self.assertTrue(c["ok"])
        self.assertGreater(c["exit"]["realized_pnl"], 0)
        self.assertEqual(len(pf.state["positions"]), 0)
        self.assertGreater(pf.state["realized_pnl"], 0)
    def test_take_profit_auto(self):
        pf = mk(self.tmp, tp_pct=10)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        closed = pf.evaluate_exits({"T1": 1.2})
        self.assertEqual(len(closed), 1)
        self.assertEqual(len(pf.state["positions"]), 0)
    def test_equity_and_persist(self):
        pf = mk(self.tmp)
        pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        eq = pf.record_equity({"T1": 1.0})
        pf2 = PaperPortfolio(state_path=pf.state_path, trades_path=pf.trades_path)
        self.assertEqual(len(pf2.state["positions"]), 1)
        self.assertAlmostEqual(pf2.equity_value({"T1": 1.0}), eq, places=2)

if __name__ == "__main__":
    unittest.main()
