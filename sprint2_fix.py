#!/usr/bin/env python3
# Sprint 2 completion: adds missing test file + fixes base.py priority patch. Idempotent.
import os, sys, subprocess

TESTS = '''# Sprint 2 — new agents + wiring tests (offline, no network).
import os, tempfile, time, unittest
from agents.momentum_agent import MomentumAgent, compute_momentum
from agents.liquidity_agent import LiquidityAgent, estimate_price_impact_pct
from agents.market_agent import MarketAgent, classify_market
from agents.whale_agent import WhaleAgent
from agents.strategy_agent import StrategyAgent, summarize_history
from agents.portfolio_agent import PortfolioAgent, summarize_positions
from brain4 import runtime
from brain4.models import AgentFinding, SourceMeta
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.base import BaseAgent

SC = {"momentum": 58, "volume_24h_usd": 40000, "liquidity_usd": 80000, "market_trend": 66,
      "market_condition": "UPTREND", "symbol": "TEST", "price_change_h1": 10,
      "price_change_h6": 8, "price_change_m5": 1, "buys_h1": 70, "sells_h1": 30}

class TestMomentum(unittest.TestCase):
    def test_alignment_and_value(self):
        m = compute_momentum(SC)
        self.assertAlmostEqual(m["momentum"], 58.0, places=1)
        self.assertEqual(m["alignment"], 100.0)
        self.assertFalse(m["momentum_fading"])
    def test_fading(self):
        s = dict(SC); s["price_change_h1"] = 2; s["price_change_h6"] = 10; s["price_change_m5"] = 1
        self.assertTrue(compute_momentum(s)["momentum_fading"])
    def test_no_scanner_insufficient(self):
        self.assertEqual(MomentumAgent().analyze("x", {}).status, "INSUFFICIENT_DATA")

class TestLiquidity(unittest.TestCase):
    def test_impact_estimate(self):
        v = estimate_price_impact_pct(80000, 50)
        self.assertIsNotNone(v); self.assertGreater(v, 0); self.assertLess(v, 1)
    def test_impact_none(self):
        self.assertIsNone(estimate_price_impact_pct(None, 50))
        self.assertIsNone(estimate_price_impact_pct(0, 50))
    def test_scores(self):
        f = LiquidityAgent().analyze("x", {"scanner": SC})
        self.assertEqual(f.status, "OK")
        self.assertIsNotNone(f.scores["price_impact_pct"])
        self.assertTrue(any("ESTIMATE" in w for w in f.warnings))

class TestMarket(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify_market(5, 9)[0], "VOLATILE")
        self.assertEqual(classify_market(5, 1)[0], "UPTREND")
        self.assertEqual(classify_market(-5, 0)[0], "DOWNTREND")
        self.assertEqual(classify_market(0, 0)[0], "SIDEWAYS")
        self.assertEqual(classify_market(None, None)[0], "UNKNOWN")
        self.assertIsNone(classify_market(None, None)[1])

class TestWhaleStrategyPortfolio(unittest.TestCase):
    def test_whale_honest(self):
        f = WhaleAgent().analyze("x", {})
        self.assertEqual(f.status, "INSUFFICIENT_DATA")
        self.assertEqual(f.scores, {})
    def test_strategy_missing(self):
        self.assertEqual(StrategyAgent(brain_path="/nonexistent.json").analyze("x", {}).status, "INSUFFICIENT_DATA")
    def test_strategy_summary_and_sample(self):
        s = summarize_history({"buckets": {"a": {"wins": 6, "losses": 4}, "b": {"wins": 5, "losses": 5}}})
        self.assertEqual(s["total"], 20)
        self.assertAlmostEqual(s["winrate"], 0.55)
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "b.json")
            open(p, "w").write('{"x": {"wins": 1, "losses": 1}}')
            self.assertEqual(StrategyAgent(brain_path=p).analyze("x", {}).status, "INSUFFICIENT_DATA")
    def test_portfolio(self):
        self.assertEqual(PortfolioAgent(state_path="/nonexistent.json").analyze("x", {}).status, "INSUFFICIENT_DATA")
        s = summarize_positions({"positions": [{"entry_price": 2, "size": 10}, {"entry": 1, "amount": 5}]})
        self.assertEqual(s["open_positions"], 2)
        self.assertAlmostEqual(s["exposure_usd"], 25.0)

class TestWiring(unittest.TestCase):
    def test_runtime_eight(self):
        self.assertEqual(runtime.agent_names(),
                         ["liquidity", "market", "momentum", "portfolio", "safety", "scanner", "strategy", "whale"])
    def test_full_pipeline_offline(self):
        class Fake(BaseAgent):
            def __init__(s, n, f):
                s.name = n; s.f = f; s.priority = 0
            def analyze(s, t, c):
                return s.f
        now = time.time()
        sf = AgentFinding(agent="scanner", scores=dict(SC), sources=[SourceMeta("dexscreener", now)])
        saf = AgentFinding(agent="safety", scores={"mint_enabled": False, "freeze_enabled": False,
            "lp_locked_pct": 95, "top10_pct": 20, "holder_distribution": 80, "token_safety": 100},
            sources=[SourceMeta("rugcheck", now)])
        mk = MarketAgent(); mk._fetch = lambda: None
        with tempfile.TemporaryDirectory() as td:
            reg = AgentRegistry()
            reg.register(Fake("scanner", sf)); reg.register(Fake("safety", saf))
            reg.register(MomentumAgent()); reg.register(LiquidityAgent()); reg.register(mk)
            reg.register(WhaleAgent())
            reg.register(StrategyAgent(brain_path=os.path.join(td, "none.json")))
            reg.register(PortfolioAgent(state_path=os.path.join(td, "none.json")))
            d = DecisionEngine(reg, log_path=os.path.join(td, "d.jsonl")).analyze("Mint")
        self.assertEqual(len(d.agent_findings), 8)
        self.assertEqual(d.agent_findings[0]["agent"], "scanner")
        self.assertTrue(any(f["agent"] == "whale" and f["status"] == "INSUFFICIENT_DATA" for f in d.agent_findings))
        self.assertEqual(d.risk_gate, "PASS")
        self.assertIn(d.decision, ("BUY_CANDIDATE", "STRONG_BUY_CANDIDATE"))

if __name__ == "__main__":
    unittest.main()
'''

def patch(path, old, new):
    if not os.path.exists(path):
        print("WARN missing:", path); return
    s = open(path, encoding="utf-8").read()
    if new in s:
        print("already patched:", path); return
    if old not in s:
        print("WARN target not found:", path); return
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    print("patched:", path)

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    for req in ("agents/momentum_agent.py", "brain4/runtime.py"):
        if not os.path.exists(req):
            sys.exit("ERROR: Sprint 2 base missing (%s). Run sprint2_install.py first." % req)
    # base.py priority (handle both spacing styles)
    bp = "agents/base.py"
    s = open(bp, encoding="utf-8").read()
    if "priority" not in s:
        done = False
        for old in ('    name="base"\n', '    name = "base"\n'):
            if old in s:
                open(bp, "w", encoding="utf-8").write(s.replace(old, old + '    priority = 10\n', 1))
                print("patched:", bp, "(priority)"); done = True; break
        if not done:
            print("WARN: base.py name line not found")
    else:
        print("already patched:", bp)
    # ensure wiring patches (idempotent)
    patch("agents/scanner_agent.py", '    name = "scanner"\n', '    name = "scanner"\n    priority = 0\n')
    patch("brain4/agent_registry.py",
          '    def run_all(self, token_address, context=None):\n        return [self._agents[n].safe_run(token_address, context or {}) for n in self.names()]\n',
          '    def run_all(self, token_address, context=None):\n        ctx = context if context is not None else {}\n        ordered = sorted(self._agents.values(), key=lambda a: (getattr(a, "priority", 10), a.name))\n        out = []\n        for a in ordered:\n            f = a.safe_run(token_address, ctx)\n            out.append(f)\n            if f.status == "OK" and f.scores:\n                ctx[a.name] = f.scores\n        return out\n')
    patch("brain4/decision_engine.py", 'findings=self.registry.run_all(token_address)', 'findings=self.registry.run_all(token_address, {})')
    # missing test file
    tp = "tests/test_v4_sprint2.py"
    if os.path.exists(tp):
        print("skip existing:", tp)
    else:
        open(tp, "w", encoding="utf-8").write(TESTS)
        print("created:", tp)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
