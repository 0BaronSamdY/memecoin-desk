#!/usr/bin/env python3
# Sprint 1 Phase A installer — additive only, v3.3 untouched.
import os, sys, subprocess

FILES = {}
FILES["core/__init__.py"] = "# v4 core package\n"
FILES["core/feature_flags.py"] = '''# Memecoin Desk v4.0 — feature flags. Safe defaults: SHADOW, no execution.
import os
def _env_bool(name, default=False):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")
V4_BRAIN_ENABLED = _env_bool("V4_BRAIN_ENABLED", True)
V4_SHADOW_MODE   = _env_bool("V4_SHADOW_MODE", True)
V4_API_ENABLED   = _env_bool("V4_API_ENABLED", True)
# HARD LOCK: LIVE cannot be enabled via env until Sprint 6 + separate approval.
LIVE_TRADING_ENABLED = False
TRADING_MODE = "SHADOW" if V4_SHADOW_MODE else "PAPER"
'''
FILES["brain4/__init__.py"] = "# v4 Trading Brain (named brain4: must NOT shadow legacy brain.py)\n"
FILES["brain4/models.py"] = '''# Brain Models — strict data contracts. stdlib dataclasses: zero new deps
# (pydantic-core requires Rust build on Android/Termux).
import time, uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
def _enum_safe(o):
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, dict):
        return {k: _enum_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_enum_safe(v) for v in o]
    return o
class DataStatus(str, Enum):
    LIVE="LIVE_DATA"; CACHED="CACHED_DATA"; STALE="STALE_DATA"; DEMO="DEMO_DATA"; UNAVAILABLE="UNAVAILABLE"; INSUFFICIENT="INSUFFICIENT_DATA"
class RiskLevel(str, Enum):
    LOW="LOW"; MEDIUM="MEDIUM"; HIGH="HIGH"; CRITICAL="CRITICAL"
class DecisionStatus(str, Enum):
    STRONG_BUY="STRONG_BUY_CANDIDATE"; BUY="BUY_CANDIDATE"; WATCH="WATCH"; HOLD="HOLD"; SELL="SELL_CANDIDATE"; REJECT="REJECT"; INSUFFICIENT="INSUFFICIENT_DATA"
class MarketCondition(str, Enum):
    UPTREND="UPTREND"; DOWNTREND="DOWNTREND"; SIDEWAYS="SIDEWAYS"; VOLATILE="VOLATILE"; UNKNOWN="UNKNOWN"
@dataclass
class SourceMeta:
    source: str
    timestamp: float
    status: str = DataStatus.LIVE.value
    quality: float = 1.0
    def age_sec(self, now=None):
        return max(0.0, (now or time.time()) - self.timestamp)
    def is_fresh(self, max_age_sec):
        return self.status in (DataStatus.LIVE.value, DataStatus.CACHED.value) and self.age_sec() <= max_age_sec
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class AgentFinding:
    agent: str
    status: str = "OK"
    scores: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    error: str = ""
    duration_ms: int = 0
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class RiskAssessment:
    level: str = RiskLevel.LOW.value
    score: float = 0.0
    gate: str = "PASS"
    checks: dict = field(default_factory=dict)
    blockers: list = field(default_factory=list)
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class Decision:
    token_address: str
    symbol: str = ""
    decision_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: float = field(default_factory=time.time)
    opportunity_score: float = 0.0
    opportunity_category: str = "LOW OPPORTUNITY"
    risk_score: float = 0.0
    risk_level: str = RiskLevel.LOW.value
    confidence: float = 0.0
    market_condition: str = MarketCondition.UNKNOWN.value
    decision: str = DecisionStatus.INSUFFICIENT.value
    explanation: str = ""
    agent_findings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    data_quality: float = 0.0
    data_freshness_sec: float = 0.0
    risk_gate: str = "INSUFFICIENT_DATA"
    strategy_version: str = ""
    weights_version: str = ""
    trading_mode: str = "SHADOW"
    def to_dict(self):
        return _enum_safe(asdict(self))
'''
FILES["brain4/scoring_engine.py"] = '''# Opportunity Scoring Engine v4.0.1 — versioned weights; missing data != zero.
WEIGHTS_VERSION = "v4.0.1"
DEFAULT_WEIGHTS = {"momentum":20,"volume":15,"liquidity":20,"market_trend":15,"holder_distribution":10,"whale_activity":10,"token_safety":10}
CATEGORIES = ((90,"VERY HIGH"),(75,"HIGH"),(60,"GOOD"),(40,"MODERATE"),(0,"LOW OPPORTUNITY"))
MIN_COVERAGE = 0.55
def clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, float(v)))
def normalize(value, lo, hi):
    if value is None:
        return None
    if hi <= lo:
        return 0.0
    return clamp((float(value)-lo)/(hi-lo)*100.0)
def category(score):
    for threshold, name in CATEGORIES:
        if score >= threshold:
            return name
    return "LOW OPPORTUNITY"
class ScoringEngine:
    def __init__(self, weights=None, version=WEIGHTS_VERSION):
        self.weights = dict(weights or DEFAULT_WEIGHTS)
        self.version = version
        if abs(sum(self.weights.values())-100) > 1e-6:
            raise ValueError("weights must sum to 100")
    def score(self, metrics):
        num=0.0; wsum=0.0; used={}
        for name, w in self.weights.items():
            v = metrics.get(name)
            if v is None:
                continue
            v = clamp(v); num += v*w; wsum += w; used[name]=v
        coverage = wsum/100.0
        score = (num/wsum) if wsum>0 else 0.0
        return {"score":round(score,2),"category":category(score),"coverage":round(coverage,3),"used":used,"weights_version":self.version}
'''
FILES["brain4/risk_gate.py"] = '''# Risk Gate — independent FAIL-CLOSED circuit. Veto regardless of Opportunity Score.
from brain4.models import RiskAssessment, RiskLevel
MAX_DATA_AGE_SEC=120; MIN_LIQUIDITY_USD=8000; MIN_LP_LOCKED_PCT=80; MAX_TOP10_PCT=45; MAX_PRICE_IMPACT_PCT=5
RISK_GATE_VERSION="v4.0.1"
class RiskGate:
    def __init__(self, config=None):
        c = dict(max_age=MAX_DATA_AGE_SEC, min_liq=MIN_LIQUIDITY_USD, min_lp=MIN_LP_LOCKED_PCT, max_top10=MAX_TOP10_PCT, max_impact=MAX_PRICE_IMPACT_PCT)
        if config:
            c.update(config)
        self.c=c; self.version=RISK_GATE_VERSION
    def assess(self, safety_scores, market, sources):
        checks={}; blockers=[]; points=0.0
        def add(name, ok, detail, critical=False, weight=0):
            nonlocal points
            checks[name]={"passed":bool(ok),"detail":detail,"critical":critical}
            if not ok:
                points += weight
                if critical:
                    blockers.append(name)
        fresh=[s for s in sources if s.is_fresh(self.c["max_age"])]
        have_safety=any(s.source=="rugcheck" for s in fresh)
        have_market=any(s.source=="dexscreener" for s in fresh)
        add("data_freshness", bool(fresh), "no fresh sources", True, 40)
        add("safety_data_present", have_safety, "rugcheck missing/stale", True, 30)
        add("market_data_present", have_market, "dexscreener missing/stale", True, 20)
        add("mint_authority", safety_scores.get("mint_enabled") is False, "mint enabled/unknown", True, 25)
        add("freeze_authority", safety_scores.get("freeze_enabled") is False, "freeze enabled/unknown", True, 25)
        liq=market.get("liquidity_usd")
        add("liquidity", liq is not None and liq>=self.c["min_liq"], "liq=%s"%liq, True, 15)
        lp=safety_scores.get("lp_locked_pct")
        add("lp_lock", lp is not None and lp>=self.c["min_lp"], "lp=%s"%lp, False, 10)
        t10=safety_scores.get("top10_pct")
        add("holder_concentration", t10 is None or t10<=self.c["max_top10"], "top10=%s"%t10, False, 10)
        imp=market.get("price_impact_pct")
        add("price_impact", imp is None or imp<=self.c["max_impact"], "imp=%s"%imp, False, 10)
        score=min(100.0,points)
        if blockers:
            gate="INSUFFICIENT_DATA" if not (have_safety and have_market) else "BLOCK"
            level=RiskLevel.CRITICAL.value
        elif score>=30: gate,level="BLOCK",RiskLevel.HIGH.value
        elif score>=10: gate,level="PASS",RiskLevel.MEDIUM.value
        else: gate,level="PASS",RiskLevel.LOW.value
        return RiskAssessment(level=level,score=score,gate=gate,checks=checks,blockers=blockers)
'''
FILES["brain4/agent_registry.py"] = '''# Agent Registry — pluggable agents without rewriting the core.
class AgentRegistry:
    def __init__(self):
        self._agents={}
    def register(self, agent):
        if agent.name in self._agents:
            raise ValueError("agent exists: %s"%agent.name)
        self._agents[agent.name]=agent
    def names(self):
        return sorted(self._agents)
    def run_all(self, token_address, context=None):
        return [self._agents[n].safe_run(token_address, context or {}) for n in self.names()]
    def status(self):
        return {n:{"registered":True} for n in self.names()}
'''
FILES["agents/__init__.py"] = "# v4 agents package\n"
FILES["agents/base.py"] = '''# BaseAgent — single contract: structured result + error capture.
import time
from abc import ABC, abstractmethod
from brain4.models import AgentFinding
class BaseAgent(ABC):
    name="base"
    @abstractmethod
    def analyze(self, token_address, context):
        raise NotImplementedError
    def safe_run(self, token_address, context=None):
        t0=time.time()
        try:
            f=self.analyze(token_address, context or {})
            if not isinstance(f, AgentFinding):
                raise TypeError("agent must return AgentFinding")
            f.duration_ms=int((time.time()-t0)*1000)
            return f
        except Exception as e:
            return AgentFinding(agent=self.name,status="ERROR",error="%s: %s"%(type(e).__name__,e),duration_ms=int((time.time()-t0)*1000))
'''
FILES["brain4/decision_engine.py"] = '''# Decision Engine — aggregates findings, computes Opportunity/Risk/Confidence,
# enforces Risk Gate veto, writes Decision Log (JSONL in Phase A; Postgres in Phase B).
# SHADOW MODE: never hands a signal to execution (Sprint 1).
import json, os, time
from brain4.models import Decision, DecisionStatus, MarketCondition, SourceMeta
from brain4.scoring_engine import ScoringEngine, MIN_COVERAGE, normalize
from brain4.risk_gate import RiskGate
from core import feature_flags as FF
STRATEGY_VERSION="shadow-v4.0.1"
LOG_PATH=os.environ.get("V4_DECISION_LOG","v4_decision_log.jsonl")
class DecisionEngine:
    def __init__(self, registry, scoring=None, gate=None, log_path=LOG_PATH):
        self.registry=registry; self.scoring=scoring or ScoringEngine(); self.gate=gate or RiskGate(); self.log_path=log_path
    def _metrics(self, findings):
        m={k:None for k in self.scoring.weights}; s={}
        for f in findings:
            s.update(f.scores or {})
        m["momentum"]=s.get("momentum")
        m["volume"]=normalize(s.get("volume_24h_usd"),0,50000)
        m["liquidity"]=normalize(s.get("liquidity_usd"),0,100000)
        m["market_trend"]=s.get("market_trend")
        m["holder_distribution"]=s.get("holder_distribution")
        m["whale_activity"]=s.get("whale_activity")
        m["token_safety"]=s.get("token_safety")
        return m,s
    def analyze(self, token_address):
        findings=self.registry.run_all(token_address)
        sources=[]
        for f in findings:
            for src in f.sources:
                sources.append(src if isinstance(src,SourceMeta) else SourceMeta(**src))
        metrics,raw=self._metrics(findings)
        opp=self.scoring.score(metrics)
        market={"liquidity_usd":raw.get("liquidity_usd"),"price_impact_pct":raw.get("price_impact_pct")}
        risk=self.gate.assess(raw,market,sources)
        fresh=[s for s in sources if s.is_fresh(self.gate.c["max_age"])]
        quality=(sum(s.quality for s in fresh)/len(fresh)) if fresh else 0.0
        age=max((s.age_sec() for s in sources),default=0.0)
        errors=[f for f in findings if f.status=="ERROR"]
        confidence=round(max(0.0,min(1.0,opp["coverage"]*(0.5+0.5*quality)*(1.0-0.15*len(errors)))),3)
        if risk.gate=="INSUFFICIENT_DATA" or opp["coverage"]<MIN_COVERAGE:
            status=DecisionStatus.INSUFFICIENT.value
        elif risk.gate=="BLOCK":
            status=DecisionStatus.REJECT.value
        elif opp["score"]>=75 and risk.level=="LOW" and confidence>=0.6:
            status=DecisionStatus.STRONG_BUY.value
        elif opp["score"]>=60 and risk.level in ("LOW","MEDIUM") and confidence>=0.45:
            status=DecisionStatus.BUY.value
        elif opp["score"]>=40:
            status=DecisionStatus.WATCH.value
        else:
            status=DecisionStatus.REJECT.value
        warns=[w for f in findings for w in f.warnings]
        if errors:
            warns+=["agent_error:%s:%s"%(f.agent,f.error) for f in errors]
        if raw.get("whale_activity") is None:
            warns.append("whale_activity: INSUFFICIENT_DATA (no verified source)")
        parts=["Opportunity %s (%s), coverage %d%%."%(opp["score"],opp["category"],int(opp["coverage"]*100)),
               "Risk %s (%s), gate=%s."%(risk.score,risk.level,risk.gate)]
        if risk.blockers:
            parts.append("Blockers: "+", ".join(risk.blockers)+".")
        parts.append("Confidence %s."%confidence)
        parts.append("Final: %s. Mode %s — signal NOT executed."%(status,FF.TRADING_MODE))
        d=Decision(token_address=token_address,symbol=raw.get("symbol",""),
            opportunity_score=opp["score"],opportunity_category=opp["category"],
            risk_score=risk.score,risk_level=risk.level,confidence=confidence,
            market_condition=raw.get("market_condition",MarketCondition.UNKNOWN.value),
            decision=status,explanation=" ".join(parts),
            agent_findings=[f.to_dict() for f in findings],warnings=warns,
            data_quality=round(quality,3),data_freshness_sec=round(age,1),
            risk_gate=risk.gate,strategy_version=STRATEGY_VERSION,
            weights_version=opp["weights_version"],trading_mode=FF.TRADING_MODE)
        self._log(d)
        return d
    def _log(self, d):
        try:
            with open(self.log_path,"a",encoding="utf-8") as fh:
                fh.write(json.dumps(d.to_dict(),ensure_ascii=False,default=str)+chr(10))
        except Exception:
            pass
'''
FILES["tests/__init__.py"] = ""
FILES["tests/test_v4_foundation.py"] = '''# Sprint 1 Phase A — 21 unit + compatibility tests (stdlib unittest, no new deps).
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
            ast.parse(open(os.path.join(ROOT,name),encoding="utf-8").read())
    def test_brain_not_shadowed(self):
        spec=find_spec("brain"); self.assertIsNotNone(spec); self.assertTrue(spec.origin.endswith("brain.py"))
    def test_legacy_untouched(self):
        out=subprocess.run(["git","diff","--name-only","HEAD","--","app.py","memecoin_desk.py","brain.py","db.py","notifier.py"],cwd=ROOT,capture_output=True,text=True).stdout.strip()
        self.assertEqual(out,"")
if __name__=="__main__":
    unittest.main()
'''
FILES["docs/SPRINT1.md"] = '''# Sprint 1 — Trading Brain Foundation (Phase A)

## Added (additive only, v3.3 untouched)
- core/feature_flags.py — SHADOW default; LIVE_TRADING_ENABLED hard-locked False.
- brain4/models.py — contracts: SourceMeta, AgentFinding, RiskAssessment, Decision.
- brain4/scoring_engine.py — weights v4.0.1 (20/15/20/15/10/10/10); missing data excluded, coverage reported.
- brain4/risk_gate.py — independent FAIL-CLOSED gate with veto (mint/freeze/freshness/liquidity critical).
- brain4/agent_registry.py + agents/base.py — pluggable agents, errors captured as findings.
- brain4/decision_engine.py — Opportunity/Risk/Confidence separated; Decision Log -> v4_decision_log.jsonl.
- tests/test_v4_foundation.py — 21 unit + compatibility tests.

## Key decisions
- Package named brain4 (NOT brain): a brain/ package would shadow legacy brain.py and break v3.3.
- dataclasses instead of Pydantic: pydantic-core requires Rust build on Android/Termux; zero new deps.
- Phase A does NOT write to Postgres: avoids db.py fail-counter side effects before migration exists.
- Whale activity: no verified source -> None -> INSUFFICIENT_DATA warning, never fabricated.

## Rollback
No existing file modified. Remove new dirs (core/ brain4/ agents/ tests/ docs/) or stay on main.

## Next (Phase B)
Scanner/Safety agents (incl. pools.add fix), API v4 blueprint + guarded app.py patch,
SQL migration 001_v4_foundation, Postgres decision persistence.
'''

def main():
    if not os.path.isfile("app.py") or not os.path.isfile("memecoin_desk.py"):
        sys.exit("ERROR: run from repo root (memecoin-desk)")
    target = "feature/trading-brain-v4-foundation"
    br = subprocess.run(["git","rev-parse","--abbrev-ref","HEAD"],capture_output=True,text=True).stdout.strip()
    if br != target:
        r = subprocess.run(["git","checkout","-b",target],capture_output=True,text=True)
        if r.returncode != 0:
            r = subprocess.run(["git","checkout",target],capture_output=True,text=True)
            if r.returncode != 0:
                sys.exit("ERROR branch: " + r.stderr)
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        created += 1; print("created:", path)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
