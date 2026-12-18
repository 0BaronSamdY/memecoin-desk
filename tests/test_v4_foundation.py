# Sprint 1 Phase A — 21 unit + compatibility tests (stdlib unittest, no new deps).
import ast, json, os, subprocess, tempfile, time, unittest
from importlib.util import find_spec
from brain4.models import AgentFinding, SourceMeta, Decision
from brain4.scoring_engine import ScoringEngine, normalize, category
from brain4.risk_gate import RiskGate
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.base import BaseAgent
from core import feature_flags as FF
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class FakeAgent(BaseAgent):
    def __init__(self, name, finding=None, boom=False):
        self.name=name; self._f=finding; self._boom=boom
    def analyze(self, t, c):
        if self._boom:
            raise RuntimeError("boom")
        return self._f
def src(name, age=0.0):
    return SourceMeta(source=name, timestamp=time.time()-age, quality=1.0)
def scanner_finding(age=0.0):
    return AgentFinding(agent="scanner", scores={"momentum":80,"volume_24h_usd":40000,"liquidity_usd":80000,"market_trend":70,"market_condition":"UPTREND","symbol":"TEST"}, sources=[src("dexscreener",age)])
def safety_finding(mint=False, age=0.0):
    return AgentFinding(agent="safety", scores={"mint_enabled":mint,"freeze_enabled":False,"lp_locked_pct":95,"top10_pct":20,"holder_distribution":85,"token_safety":90}, sources=[src("rugcheck",age)])
def build(findings, log):
    reg=AgentRegistry()
    for f in findings:
        reg.register(FakeAgent(f.agent,f))
    return DecisionEngine(reg,log_path=log)
class TestScoring(unittest.TestCase):
    def test_weights(self):
        with self.assertRaises(ValueError): ScoringEngine(weights={"momentum":99})
    def test_norm(self):
        self.assertIsNone(normalize(None,0,100)); self.assertEqual(normalize(50,0,100),50.0)
        self.assertEqual(normalize(-5,0,100),0.0); self.assertEqual(normalize(200,0,100),100.0)
    def test_missing_not_zero(self):
        r=ScoringEngine().score({"momentum":100}); self.assertEqual(r["score"],100.0); self.assertAlmostEqual(r["coverage"],0.2)
    def test_cats(self):
        self.assertEqual(category(90),"VERY HIGH"); self.assertEqual(category(60),"GOOD"); self.assertEqual(category(0),"LOW OPPORTUNITY")
class TestRiskGate(unittest.TestCase):
    def test_pass(self):
        r=RiskGate().assess(safety_finding().scores,{"liquidity_usd":80000},[src("dexscreener"),src("rugcheck")])
        self.assertEqual(r.gate,"PASS"); self.assertEqual(r.level,"LOW")
    def test_mint(self):
        r=RiskGate().assess(safety_finding(True).scores,{"liquidity_usd":80000},[src("dexscreener"),src("rugcheck")])
        self.assertEqual(r.gate,"BLOCK"); self.assertIn("mint_authority",r.blockers)
    def test_failclosed(self):
        self.assertEqual(RiskGate().assess({},{"liquidity_usd":80000},[src("dexscreener")]).gate,"INSUFFICIENT_DATA")
    def test_stale(self):
        r=RiskGate().assess(safety_finding().scores,{"liquidity_usd":80000},[src("dexscreener",9999),src("rugcheck",9999)])
        self.assertEqual(r.gate,"INSUFFICIENT_DATA")
class TestDecisionEngine(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.log=os.path.join(self.tmp.name,"d.jsonl")
    def tearDown(self):
        self.tmp.cleanup()
    def test_strong_buy(self):
        d=build([scanner_finding(),safety_finding()],self.log).analyze("G")
        self.assertEqual(d.decision,"STRONG_BUY_CANDIDATE"); self.assertEqual(d.trading_mode,"SHADOW")
        self.assertGreaterEqual(d.opportunity_score,75); self.assertEqual(d.risk_gate,"PASS")
    def test_veto(self):
        d=build([scanner_finding(),safety_finding(True)],self.log).analyze("B")
        self.assertEqual(d.decision,"REJECT"); self.assertGreater(d.opportunity_score,60); self.assertEqual(d.risk_gate,"BLOCK")
    def test_empty(self):
        self.assertEqual(build([],self.log).analyze("X").decision,"INSUFFICIENT_DATA")
    def test_stale_decision(self):
        self.assertEqual(build([scanner_finding(9999),safety_finding(age=9999)],self.log).analyze("S").decision,"INSUFFICIENT_DATA")
    def test_log(self):
        e=build([scanner_finding(),safety_finding()],self.log)
        d1=e.analyze("G"); d2=e.analyze("G")
        with open(self.log,encoding="utf-8") as fh:
            lines=fh.read().strip().splitlines()
        self.assertEqual(len(lines),2); self.assertNotEqual(d1.decision_id,d2.decision_id)
        rec=json.loads(lines[0]); self.assertEqual(rec["trading_mode"],"SHADOW"); self.assertIn("explanation",rec)
    def test_error_agent(self):
        reg=AgentRegistry(); reg.register(FakeAgent("scanner",scanner_finding())); reg.register(FakeAgent("safety",boom=True))
        d=DecisionEngine(reg,log_path=self.log).analyze("E")
        self.assertTrue(any(w.startswith("agent_error:safety") for w in d.warnings)); self.assertEqual(d.decision,"INSUFFICIENT_DATA")
class TestRegistry(unittest.TestCase):
    def test_dup(self):
        reg=AgentRegistry(); reg.register(FakeAgent("a",scanner_finding()))
        with self.assertRaises(ValueError): reg.register(FakeAgent("a",scanner_finding()))
    def test_safe_run(self):
        f=FakeAgent("b",boom=True).safe_run("x"); self.assertEqual(f.status,"ERROR"); self.assertIn("RuntimeError",f.error)
class TestFlagsAndModels(unittest.TestCase):
    def test_live_lock(self):
        self.assertFalse(FF.LIVE_TRADING_ENABLED); self.assertEqual(FF.TRADING_MODE,"SHADOW")
    def test_serializable(self):
        json.dumps(Decision(token_address="x").to_dict()); json.dumps(scanner_finding().to_dict())
class TestCompatibility(unittest.TestCase):
    def test_legacy_syntax(self):
        for name in ("app.py","memecoin_desk.py","brain.py","db.py","notifier.py"):
            with open(os.path.join(ROOT,name),encoding="utf-8") as fh:
                ast.parse(fh.read())
    def test_brain_not_shadowed(self):
        spec=find_spec("brain"); self.assertIsNotNone(spec); self.assertTrue(spec.origin.endswith("brain.py"))
    def test_legacy_untouched(self):
        out=subprocess.run(["git","diff","--name-only","HEAD","--","app.py","memecoin_desk.py","brain.py","db.py","notifier.py"],cwd=ROOT,capture_output=True,text=True).stdout.strip()
        self.assertEqual(out,"")
if __name__=="__main__":
    unittest.main()
