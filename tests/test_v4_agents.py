# Phase B1 — offline agent tests (no network). Pure helpers + engine integration.
import os, tempfile, time, unittest
from agents.scanner_agent import pair_to_scores
from agents.safety_agent import report_to_scores, extract_pool_addresses
from brain4.models import AgentFinding, SourceMeta
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.base import BaseAgent

class TestPoolFix(unittest.TestCase):
    def test_list_value_no_crash(self):
        r = {"markets": [{"pubkey": ["x", "y"], "liquidityA": {"address": "AddrA"}}]}
        self.assertEqual(extract_pool_addresses(r), {"AddrA"})
    def test_dict_and_str(self):
        r = {"markets": [{"pubkey": "P1", "liquidityB": {"pubkey": "P2"}, "liquidityA": None}]}
        self.assertEqual(extract_pool_addresses(r), {"P1", "P2"})
    def test_empty(self):
        self.assertEqual(extract_pool_addresses({}), set())

class TestScannerMetrics(unittest.TestCase):
    def test_pair_to_scores(self):
        p = {"chainId": "solana", "baseToken": {"symbol": "TEST"}, "liquidity": {"usd": 80000},
             "volume": {"h24": 40000}, "priceChange": {"h1": 10, "h6": 8, "h24": 20, "m5": 1},
             "txns": {"h1": {"buys": 70, "sells": 30}}}
        s = pair_to_scores(p)
        self.assertEqual(s["symbol"], "TEST")
        self.assertEqual(s["liquidity_usd"], 80000)
        self.assertEqual(s["volume_24h_usd"], 40000)
        self.assertIsNotNone(s["momentum"])
        self.assertEqual(s["market_condition"], "UPTREND")
    def test_missing_fields(self):
        s = pair_to_scores({"chainId": "solana"})
        self.assertIsNone(s["momentum"])
        self.assertIsNone(s["liquidity_usd"])

class TestSafetyScores(unittest.TestCase):
    def test_clean(self):
        rep = {"mintAuthority": None, "freezeAuthority": None, "topHolders": [{"pct": 2}] * 10,
               "markets": [{"lp": {"lpLockedPct": 95}}], "risks": []}
        s = report_to_scores(rep)
        self.assertFalse(s["mint_enabled"])
        self.assertFalse(s["freeze_enabled"])
        self.assertEqual(s["top10_pct"], 20)
        self.assertEqual(s["lp_locked_pct"], 95)
        self.assertGreaterEqual(s["token_safety"], 80)
    def test_mint_enabled(self):
        s = report_to_scores({"mintAuthority": "Addr", "freezeAuthority": None, "risks": []})
        self.assertTrue(s["mint_enabled"])
        self.assertLess(s["token_safety"], 70)
    def test_missing_authority_unknown(self):
        s = report_to_scores({"risks": []})
        self.assertIsNone(s["mint_enabled"])
        self.assertIsNone(s["token_safety"])

class TestIntegrationOffline(unittest.TestCase):
    def test_real_shapes_feed_engine(self):
        pair = {"chainId": "solana", "baseToken": {"symbol": "TEST"}, "liquidity": {"usd": 80000},
                "volume": {"h24": 40000}, "priceChange": {"h1": 10, "h6": 8, "h24": 20},
                "txns": {"h1": {"buys": 70, "sells": 30}}}
        rep = {"mintAuthority": None, "freezeAuthority": None, "topHolders": [{"pct": 2}] * 10,
               "markets": [{"lp": {"lpLockedPct": 95}}], "risks": []}
        now = time.time()
        f1 = AgentFinding(agent="scanner", scores=pair_to_scores(pair), sources=[SourceMeta("dexscreener", now)])
        f2 = AgentFinding(agent="safety", scores=report_to_scores(rep), sources=[SourceMeta("rugcheck", now)])
        class A(BaseAgent):
            def __init__(s, n, f):
                s.name = n; s.f = f
            def analyze(s, t, c):
                return s.f
        reg = AgentRegistry(); reg.register(A("scanner", f1)); reg.register(A("safety", f2))
        with tempfile.TemporaryDirectory() as td:
            d = DecisionEngine(reg, log_path=os.path.join(td, "d.jsonl")).analyze("Mint")
        self.assertEqual(d.risk_gate, "PASS")
        self.assertIn(d.decision, ("STRONG_BUY_CANDIDATE", "BUY_CANDIDATE"))

if __name__ == "__main__":
    unittest.main()
