import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from execution.paper_portfolio import PaperPortfolio


class TrailingStop(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.paths = dict(state_path=d + "/s.json", trades_path=d + "/t.jsonl")
        pf = PaperPortfolio(**self.paths)
        pf.state["positions"]["a"] = {"id": "a", "token": "T", "symbol": "E", "qty": 80.0, "entry_exec": 1.0,
                                      "filled_notional": 80.0, "fees_paid": 0.2, "ts": 0,
                                      "last_price": 1.0, "tp": 1.2, "sl": 0.94, "status": "FILLED"}
        pf.save()

    def step(self, price):
        pf = PaperPortfolio(**self.paths)   # как сторож: заново с диска
        closed = pf.evaluate_exits({"T": price})
        return closed, pf.state["positions"].get("a")

    def test_not_armed_below_12(self):
        self.assertEqual(self.step(1.11)[1]["sl"], 0.94)

    def test_follows_peak_and_never_drops(self):
        self.assertAlmostEqual(self.step(1.13)[1]["sl"], 1.13 * 0.94)
        self.assertAlmostEqual(self.step(1.18)[1]["sl"], 1.18 * 0.94)
        closed, pos = self.step(1.12)
        self.assertEqual(closed, [])
        self.assertAlmostEqual(pos["sl"], 1.18 * 0.94)

    def test_exit_by_trailing_stop(self):
        self.step(1.18)
        closed, pos = self.step(1.10)
        self.assertEqual(closed[0]["reason"], "trailing_stop")
        self.assertGreater(closed[0]["exit"]["realized_pnl"], 0)
        self.assertIsNone(pos)

    def test_plain_stop_and_take_profit_unchanged(self):
        self.assertEqual(self.step(0.93)[0][0]["reason"], "stop_loss")
        self.setUp()
        self.assertEqual(self.step(1.21)[0][0]["reason"], "take_profit")


if __name__ == "__main__":
    unittest.main()
