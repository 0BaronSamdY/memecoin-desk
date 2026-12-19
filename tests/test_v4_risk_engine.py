# Sprint 3 — Risk Engine + anomaly detection tests (offline).
import os, tempfile, time, unittest
from brain4.risk_engine import RiskEngine
from brain4.models import AgentFinding, SourceMeta
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.base import BaseAgent

def src(n, age=0.0):
    return SourceMeta(source=n, timestamp=time.time() - age, quality=1.0)

CLEAN = {"mint_enabled": False, "freeze_enabled": False, "top10_pct": 20, "lp_locked_pct": 95,
         "holder_distribution": 80, "token_safety": 100, "liquidity_usd": 80000}

class TestRiskEngine(unittest.TestCase):
    def test_clean_pass_low(self):
        r = RiskEngine().evaluate(CLEAN, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertEqual(r["gate"], "PASS"); self.assertEqual(r["level"], "LOW"); self.assertEqual(r["anomalies"], [])
    def test_mint_block(self):
        s = dict(CLEAN); s["mint_enabled"] = True
        r = RiskEngine().evaluate(s, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertEqual(r["gate"], "BLOCK"); self.assertIn("mint_authority", r["blockers"])
    def test_honeypot_block(self):
        s = dict(CLEAN); s["sellability_risk"] = True
        r = RiskEngine().evaluate(s, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertEqual(r["gate"], "BLOCK"); self.assertIn("sellability_honeypot", r["blockers"])
    def test_insider_anomaly(self):
        s = dict(CLEAN); s["insider_pct"] = 35
        r = RiskEngine().evaluate(s, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertTrue(any("insider" in a for a in r["anomalies"]))
        self.assertIn(r["level"], ("MEDIUM", "HIGH", "CRITICAL"))
    def test_wash_trading_anomaly(self):
        s = dict(CLEAN); s["vol_liq_ratio"] = 60
        r = RiskEngine().evaluate(s, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertTrue(any("wash" in a for a in r["anomalies"]))
    def test_spike_anomaly(self):
        s = dict(CLEAN); s["price_change_m5"] = 25
        r = RiskEngine().evaluate(s, {"liquidity_usd": 80000}, [src("dexscreener"), src("rugcheck")])
        self.assertTrue(any("m5" in a for a in r["anomalies"]))
    def test_stale_insufficient(self):
        r = RiskEngine().evaluate(CLEAN, {"liquidity_usd": 80000}, [src("dexscreener", 9999), src("rugcheck", 9999)])
        self.assertEqual(r["gate"], "INSUFFICIENT_DATA")

class TestEngineIntegration(unittest.TestCase):
    def test_anomaly_downgrades_but_not_blocks(self):
        class Fake(BaseAgent):
            def __init__(s, n, f):
                s.name = n; s.f = f; s.priority = 0 if n == "scanner" else 1
            def analyze(s, t, c):
                return s.f
        now = time.time()
        sc = AgentFinding(agent="scanner", scores={"momentum": 80, "volume_24h_usd": 40000,
            "liquidity_usd": 80000, "market_trend": 70, "market_condition": "UPTREND", "symbol": "T",
            "price_change_h1": 10, "price_change_h6": 8, "buys_h1": 70, "sells_h1": 30},
            sources=[src("dexscreener", 0)])
        saf = AgentFinding(agent="safety", scores=dict(CLEAN, vol_liq_ratio=60), sources=[src("rugcheck", 0)])
        reg = AgentRegistry(); reg.register(Fake("scanner", sc)); reg.register(Fake("safety", saf))
        with tempfile.TemporaryDirectory() as td:
            d = DecisionEngine(reg, log_path=os.path.join(td, "d.jsonl")).analyze("M")
        self.assertEqual(d.risk_gate, "PASS")
        self.assertEqual(d.risk_level, "MEDIUM")
        self.assertTrue(any(w.startswith("anomaly:") for w in d.warnings))
        self.assertIn(d.decision, ("BUY_CANDIDATE", "WATCH"))

if __name__ == "__main__":
    unittest.main()
