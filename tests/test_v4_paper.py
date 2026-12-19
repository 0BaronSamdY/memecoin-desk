# Sprint 4A — paper execution engine tests (offline).
import time, unittest
from execution.paper_executor import simulate_entry, simulate_exit, max_drawdown, estimate_impact_pct

class TestPaperExecutor(unittest.TestCase):
    def test_entry_filled_with_costs(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        self.assertEqual(e["status"], "FILLED")
        self.assertGreater(e["exec_price"], 1.0)
        self.assertGreater(e["fees_paid"], 0)
        self.assertGreater(e["qty"], 0)
        self.assertEqual(e["unfilled_notional"], 0.0)
    def test_partial_fill_cap(self):
        e = simulate_entry(1.0, 10_000, 5_000.0)
        self.assertEqual(e["status"], "PARTIAL")
        self.assertAlmostEqual(e["filled_notional"], 200.0)
        self.assertAlmostEqual(e["unfilled_notional"], 4_800.0)
    def test_stale_rejected(self):
        e = simulate_entry(1.0, 1_000_000, 100.0, price_ts=time.time() - 9999)
        self.assertEqual(e["status"], "REJECTED")
        self.assertEqual(e["reason"], "stale_price")
    def test_no_price_rejected(self):
        e = simulate_entry(None, 1_000_000, 100.0)
        self.assertEqual(e["status"], "REJECTED")
    def test_exit_pnl_positive_on_raise(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        x = simulate_exit(e, 1.2)
        self.assertEqual(x["status"], "CLOSED")
        self.assertGreater(x["realized_pnl"], 0)
    def test_exit_pnl_negative_on_drop(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        x = simulate_exit(e, 0.8)
        self.assertLess(x["realized_pnl"], 0)
    def test_exit_without_entry_rejected(self):
        self.assertEqual(simulate_exit(None, 1.2)["status"], "REJECTED")
    def test_max_drawdown(self):
        self.assertAlmostEqual(max_drawdown([100, 120, 90, 110]), 25.0)
    def test_impact_none_on_bad_input(self):
        self.assertIsNone(estimate_impact_pct(0, 100))
        self.assertIsNone(estimate_impact_pct(1000, 0))

if __name__ == "__main__":
    unittest.main()
