# Paper price-sanity guards (offline).
import os, tempfile, types, unittest
from execution.paper_portfolio import PaperPortfolio

def dec(tok="T", sym="T"):
    return types.SimpleNamespace(risk_gate="PASS", decision="BUY_CANDIDATE",
                                 token_address=tok, symbol=sym)

class TestPaperGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pf = PaperPortfolio(state_path=os.path.join(self.tmp.name, "s.json"),
                                 trades_path=os.path.join(self.tmp.name, "t.jsonl"))
        r = self.pf.open_position(dec(), 1.0, 1_000_000)
        self.assertTrue(r["ok"], r)
        self.pid = r["position"]["id"]
    def tearDown(self):
        self.tmp.cleanup()
    def test_close_rejects_absurd_price(self):
        r = self.pf.close_position(self.pid, 1000.0, "take_profit")
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "bad_price_feed")
    def test_evaluate_exits_skips_absurd(self):
        closed = self.pf.evaluate_exits({"T": 1000.0})
        self.assertEqual(closed, [])
        self.assertIn(self.pid, self.pf.state["positions"])
    def test_mark_ignores_absurd(self):
        before = self.pf.state["positions"][self.pid]["last_price"]
        self.pf.mark({"T": 1000.0})
        self.assertEqual(self.pf.state["positions"][self.pid]["last_price"], before)
    def test_normal_close_logs_and_bounds(self):
        r = self.pf.close_position(self.pid, 1.2, "take_profit")
        self.assertTrue(r["ok"], r)
        self.assertLessEqual(abs(r["exit"]["realized_pnl"]),
                             self.pf.state.get("balance_initial", 1000) * 10)
        with open(self.pf.trades_path, encoding="utf-8") as fh:
            kinds = [__import__("json").loads(l)["kind"] for l in fh if l.strip()]
        self.assertIn("CLOSE", kinds)

    def test_collapse_closes_and_alerts(self):
        closed = self.pf.evaluate_exits({"T": 0.005})
        self.assertTrue(closed[0]["ok"], closed)
        self.assertNotIn(self.pid, self.pf.state["positions"])
        self.assertEqual(self.pf.state["alerts"][0]["type"], "stop_gap")
    def test_ordinary_stop_has_no_alert(self):
        entry = self.pf.state["positions"][self.pid]["entry_exec"]
        closed = self.pf.evaluate_exits({"T": entry * 0.935})
        self.assertEqual(closed[0]["reason"], "stop_loss")
        self.assertNotIn("alerts", self.pf.state)
    def test_user_limits(self):
        pos = self.pf.state["positions"][self.pid]
        self.assertAlmostEqual(pos["sl"] / pos["entry_exec"], 0.94)
        self.assertAlmostEqual(pos["filled_notional"], 80.0)

if __name__ == "__main__":
    unittest.main()
