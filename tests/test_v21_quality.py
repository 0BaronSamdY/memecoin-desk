# Entry-quality gate (offline).
import types, unittest
from brain4 import smart_scanner as ss

def dec(liq=100000, pump=5, age=48, safety="OK"):
    return types.SimpleNamespace(
        agent_findings=[
            {"agent": "scanner", "scores": {"liquidity_usd": liq, "price_change_h1": pump, "age_hours": age}},
            {"agent": "safety", "status": safety},
        ], risk_gate="PASS", decision="BUY_CANDIDATE")

class TestQuality(unittest.TestCase):
    def test_good_passes(self):
        self.assertIsNone(ss._quality_block(dec()))
    def test_low_liq(self):
        self.assertEqual(ss._quality_block(dec(liq=1000)), "low_liquidity")
    def test_pump(self):
        self.assertEqual(ss._quality_block(dec(pump=80)), "chasing_pump")
    def test_young(self):
        self.assertEqual(ss._quality_block(dec(age=2)), "too_young")
    def test_unsafe(self):
        self.assertEqual(ss._quality_block(dec(safety="ERROR")), "safety_not_ok")
    def test_scan_forces_reject(self):
        bad = dec(liq=1000)
        out = ss.scan(limit=1, discover_fn=lambda lim: ["M"], engine=types.SimpleNamespace(analyze=lambda m: bad))
        self.assertEqual(out[0].decision, "REJECT")
        self.assertEqual(out[0].risk_gate, "BLOCK")

if __name__ == "__main__":
    unittest.main()
