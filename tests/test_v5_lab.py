# Sprint 5B — strategy store + backtest + walk-forward tests (offline, temp store).
import os, tempfile, unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["V4_STRATEGY_STORE"] = os.path.join(_TMP.name, "sv.json")
from learning import strategy_store as store, backtest

WIN_MET = {"momentum": 80, "volume": 80, "liquidity": 80, "market_trend": 80,
           "holder_distribution": 80, "token_safety": 80}
LOSS_MET = {"momentum": 10, "volume": 80, "liquidity": 80, "market_trend": 80,
            "holder_distribution": 80, "token_safety": 80}
CAND = {"momentum": 60, "volume": 8, "liquidity": 8, "market_trend": 8,
        "holder_distribution": 8, "token_safety": 8}

def _ev(did, label, fwd):
    return {"decision_id": did, "label": label, "kind": "buy", "source": "SHADOW",
            "forward_return_pct": fwd, "strategy_version": "v4.0.1"}

def _decs():
    return {"d1": {"decision_id": "d1", "risk_gate": "PASS", "metrics_used": WIN_MET, "timestamp": 1},
            "d2": {"decision_id": "d2", "risk_gate": "PASS", "metrics_used": LOSS_MET, "timestamp": 2}}

def _evals():
    return [_ev("d1", "WIN", 10.0), _ev("d2", "FALSE_POSITIVE", -5.0)]

class TestStore(unittest.TestCase):
    def test_baseline_active(self):
        act = store.get_active()
        self.assertEqual(act["version"], "v4.0.1"); self.assertEqual(act["status"], "active")
    def test_propose_validates(self):
        with self.assertRaises(ValueError):
            store.propose({"momentum": 99})
    def test_approve_rollback(self):
        v = store.propose(dict(CAND), note="test")
        self.assertEqual(store.get(v)["status"], "candidate")
        store.approve(v)
        self.assertEqual(store.get_active()["version"], v)
        self.assertEqual(store.get("v4.0.1")["status"], "superseded")
        store.rollback("v4.0.1")
        self.assertEqual(store.get_active()["version"], "v4.0.1")

class TestBacktest(unittest.TestCase):
    def test_candidate_beats_active_here(self):
        act = store.get("v4.0.1")
        sa = backtest.stats(_evals(), _decs(), act["weights"], act["thresholds"])
        sc = backtest.stats(_evals(), _decs(), CAND, act["thresholds"])
        self.assertEqual(sa["taken"], 2); self.assertAlmostEqual(sa["win_rate"], 0.5)
        self.assertEqual(sc["taken"], 1); self.assertAlmostEqual(sc["win_rate"], 1.0)
    def test_gate_blocks_take(self):
        d = _decs(); d["d1"]["risk_gate"] = "BLOCK"
        act = store.get("v4.0.1")
        s = backtest.stats(_evals(), d, act["weights"], act["thresholds"])
        self.assertEqual(s["taken"], 1)
    def test_walkforward_and_overfit(self):
        act = store.get("v4.0.1")
        wf = backtest.walk_forward(_evals(), _decs(), CAND, act["weights"], act["thresholds"], act["thresholds"])
        self.assertIn("in_sample", wf); self.assertIn("out_of_sample", wf)
        self.assertFalse(backtest.overfit_flag(None))
        self.assertFalse(backtest.overfit_flag(wf))

if __name__ == "__main__":
    unittest.main()
