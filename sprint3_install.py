#!/usr/bin/env python3
# Sprint 3 — independent Risk Engine + anomaly detection + safety headers. Additive.
import os, sys, subprocess

FILES = {}
FILES["brain4/risk_engine.py"] = '''# Independent Risk Engine (Sprint 3) — extended checks + anomaly detection.
# Fail-closed; veto power; never fabricates. Separate from Opportunity scoring.
from brain4.models import RiskLevel

RISK_ENGINE_VERSION = "v3.0.1"
MAX_DATA_AGE_SEC = 120
MIN_LIQUIDITY_USD = 8000
MAX_TOP10_PCT = 45
MAX_INSIDER_PCT = 20
VOL_LIQ_SUS = 30
VOL_LIQ_HIGH = 50
SPIKE_M5_PCT = 20
SPIKE_H1_PCT = 50

class RiskEngine:
    def __init__(self, config=None):
        c = dict(max_age=MAX_DATA_AGE_SEC, min_liq=MIN_LIQUIDITY_USD, max_top10=MAX_TOP10_PCT,
                 max_insider=MAX_INSIDER_PCT, vol_sus=VOL_LIQ_SUS, vol_high=VOL_LIQ_HIGH,
                 spike_m5=SPIKE_M5_PCT, spike_h1=SPIKE_H1_PCT)
        if config:
            c.update(config)
        self.c = c
        self.version = RISK_ENGINE_VERSION
    def evaluate(self, scores, market, sources):
        checks = {}; anomalies = []; blockers = []; points = 0.0
        fresh = [s for s in sources if s.is_fresh(self.c["max_age"])]
        have_safety = any(s.source == "rugcheck" for s in fresh)
        have_market = any(s.source == "dexscreener" for s in fresh)
        checks["data_freshness"] = bool(fresh)
        checks["safety_data"] = have_safety
        checks["market_data"] = have_market
        if not fresh:
            blockers.append("data_freshness"); points += 40
        if not have_safety:
            blockers.append("safety_data"); points += 30
        if not have_market:
            blockers.append("market_data"); points += 20
        mint = scores.get("mint_enabled"); freeze = scores.get("freeze_enabled")
        checks["mint_authority"] = mint is False
        checks["freeze_authority"] = freeze is False
        if mint is not False:
            blockers.append("mint_authority"); points += 25
        if freeze is not False:
            blockers.append("freeze_authority"); points += 25
        liq = market.get("liquidity_usd")
        if liq is None:
            liq = scores.get("liquidity_usd")
        checks["liquidity"] = liq is not None and liq >= self.c["min_liq"]
        if not checks["liquidity"]:
            blockers.append("liquidity"); points += 15
        sell = scores.get("sellability_risk")
        checks["sellability"] = sell is not True
        if sell is True:
            blockers.append("sellability_honeypot"); points += 30
        top10 = scores.get("top10_pct"); insider = scores.get("insider_pct"); lp = scores.get("lp_locked_pct")
        checks["holder_concentration"] = top10 is None or top10 <= self.c["max_top10"]
        checks["insider_allocation"] = insider is None or insider <= self.c["max_insider"]
        checks["lp_lock"] = lp is None or lp >= 80
        if lp is not None and lp < 80:
            points += 10
        if top10 is not None and top10 > self.c["max_top10"]:
            points += 10
        if insider is not None and insider > self.c["max_insider"]:
            points += 15
            anomalies.append("insider/dev allocation high: %s%%" % round(insider, 1))
        ratio = scores.get("vol_liq_ratio")
        if ratio is not None and ratio > self.c["vol_high"]:
            points += 15
            anomalies.append("volume/liquidity extreme %s (possible wash trading)" % round(ratio, 1))
        elif ratio is not None and ratio > self.c["vol_sus"]:
            points += 8
            anomalies.append("volume/liquidity elevated %s" % round(ratio, 1))
        m5 = scores.get("price_change_m5"); h1 = scores.get("price_change_h1")
        if m5 is not None and abs(m5) >= self.c["spike_m5"]:
            points += 8
            anomalies.append("price spike m5 %s%%" % m5)
        if h1 is not None and abs(h1) >= self.c["spike_h1"]:
            points += 10
            anomalies.append("price spike h1 %s%%" % h1)
        score = min(100.0, points)
        if blockers:
            gate = "INSUFFICIENT_DATA" if not (have_safety and have_market) else "BLOCK"
            level = RiskLevel.CRITICAL.value
        elif score >= 30:
            gate, level = "BLOCK", RiskLevel.HIGH.value
        elif score >= 10:
            gate, level = "PASS", RiskLevel.MEDIUM.value
        elif anomalies:
            gate, level = "PASS", RiskLevel.MEDIUM.value
        else:
            gate, level = "PASS", RiskLevel.LOW.value
        return {"level": level, "score": score, "gate": gate, "checks": checks,
                "anomalies": anomalies, "blockers": blockers, "version": self.version}
'''
FILES["tests/test_v4_risk_engine.py"] = '''# Sprint 3 — Risk Engine + anomaly detection tests (offline).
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
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        open(path, "w", encoding="utf-8").write(content)
        created += 1; print("created:", path)
    # feature flag
    fp = "core/feature_flags.py"
    s = open(fp, encoding="utf-8").read()
    if "V4_RISK_ENGINE" not in s:
        open(fp, "a", encoding="utf-8").write('\nV4_RISK_ENGINE = _env_bool("V4_RISK_ENGINE", True)\n')
        print("updated:", fp)
    # safety agent: insider + sellability
    patch("agents/safety_agent.py",
          '    risks = report.get("risks") or []\n',
          '    risks = report.get("risks") or []\n    insider_pct = 0.0\n    for h in (report.get("topHolders") or []):\n        if isinstance(h, dict) and h.get("insider"):\n            p = _f(h.get("pct"))\n            if p is not None:\n                insider_pct += p\n    _names = " ".join(str(r.get("name", "")).lower() for r in risks if isinstance(r, dict))\n    sellability_risk = any(k in _names for k in ("honeypot", "sell tax", "transfer tax", "cannot sell"))\n')
    patch("agents/safety_agent.py",
          '        "rugcheck_risk_count": len(risks),\n',
          '        "rugcheck_risk_count": len(risks),\n        "insider_pct": insider_pct,\n        "sellability_risk": sellability_risk,\n')
    # decision engine: run Risk Engine + merge anomalies
    patch("brain4/decision_engine.py",
          '        risk=self.gate.assess(raw,market,sources)\n',
          '        risk=self.gate.assess(raw,market,sources)\n        _re_extra=[]\n        if FF.V4_RISK_ENGINE:\n            try:\n                from brain4.risk_engine import RiskEngine\n                _rep=RiskEngine().evaluate(raw,market,sources)\n                for _a in _rep.get("anomalies",[]):\n                    _re_extra.append("anomaly: "+_a)\n                if _rep.get("gate")=="BLOCK" and risk.gate=="PASS":\n                    risk.gate="BLOCK"\n                if _rep.get("gate")=="INSUFFICIENT_DATA" and risk.gate=="PASS":\n                    risk.gate="INSUFFICIENT_DATA"\n                _ord={"LOW":0,"MEDIUM":1,"HIGH":2,"CRITICAL":3}\n                if _ord.get(_rep.get("level"),0)>_ord.get(risk.level,0):\n                    risk.level=_rep["level"]\n                if _rep.get("score",0)>risk.score:\n                    risk.score=_rep["score"]\n                risk.blockers=list(set(list(risk.blockers)+list(_rep.get("blockers",[]))))\n            except Exception:\n                _re_extra=[]\n')
    patch("brain4/decision_engine.py",
          '        warns=[w for f in findings for w in f.warnings]\n',
          '        warns=[w for f in findings for w in f.warnings]+_re_extra\n')
    # security headers on v4 API
    ap = "api_v4.py"
    s = open(ap, encoding="utf-8").read()
    if "_sec_headers" not in s:
        with open(ap, "a", encoding="utf-8") as fh:
            fh.write('\n\n@v4_bp.after_request\n'
                     'def _sec_headers(resp):\n'
                     '    resp.headers["X-Content-Type-Options"] = "nosniff"\n'
                     '    resp.headers["X-Frame-Options"] = "DENY"\n'
                     '    resp.headers["Referrer-Policy"] = "no-referrer"\n'
                     '    return resp\n')
        print("patched:", ap, "(security headers)")
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Sprint 3" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 3 — Risk Intelligence\n'
                         '- brain4/risk_engine.py — independent extended checks + anomaly detection (insider/dev, sellability/honeypot, wash-trading vol/liq, price spikes). Fail-closed, veto.\n'
                         '- safety_agent now emits insider_pct + sellability_risk from RugCheck.\n'
                         '- decision_engine runs RiskEngine behind V4_RISK_ENGINE; anomalies -> warnings + level/gate escalation.\n'
                         '- /api/v4 security headers (nosniff/DENY/no-referrer). CSRF deferred to Security sprint (login flow); analyze JSON-POST already same-origin+Content-Type protected.\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
