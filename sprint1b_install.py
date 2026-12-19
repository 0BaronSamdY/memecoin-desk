#!/usr/bin/env python3
# Sprint 1 Phase B1 installer — additive; app.py NOT touched.
import os, sys, subprocess

FILES = {}
FILES["agents/scanner_agent.py"] = '''# Scanner Agent — real DexScreener market snapshot (single token). No fabricated data.
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import normalize, clamp

DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/"

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def pair_to_scores(pair):
    pc = pair.get("priceChange") or {}
    h1 = _f(pc.get("h1")); h6 = _f(pc.get("h6")); h24 = _f(pc.get("h24"))
    tx = (pair.get("txns") or {}).get("h1") or {}
    buys = _f(tx.get("buys")) or 0.0
    sells = _f(tx.get("sells")) or 0.0
    total = buys + sells
    buy_ratio = (buys / total) if total > 0 else None
    pm = normalize(h1, -20, 40)
    bp = (buy_ratio * 100.0) if buy_ratio is not None else None
    if pm is not None and bp is not None:
        momentum = clamp(0.6 * pm + 0.4 * bp)
    elif pm is not None:
        momentum = pm
    elif bp is not None:
        momentum = bp
    else:
        momentum = None
    trend = normalize(h6, -25, 25) if h6 is not None else normalize(h24, -50, 50)
    if h1 is not None and abs(h1) >= 15:
        cond = "VOLATILE"
    elif h6 is not None and h6 > 3:
        cond = "UPTREND"
    elif h6 is not None and h6 < -3:
        cond = "DOWNTREND"
    elif h6 is not None:
        cond = "SIDEWAYS"
    else:
        cond = "UNKNOWN"
    return {
        "symbol": (pair.get("baseToken") or {}).get("symbol") or "",
        "price_usd": _f(pair.get("priceUsd")),
        "liquidity_usd": _f((pair.get("liquidity") or {}).get("usd")),
        "volume_24h_usd": _f((pair.get("volume") or {}).get("h24")),
        "momentum": momentum,
        "market_trend": trend,
        "market_condition": cond,
        "price_change_h1": h1,
        "price_change_h6": h6,
        "price_change_h24": h24,
        "buys_h1": buys,
        "sells_h1": sells,
        "pair_address": pair.get("pairAddress") or "",
    }

class ScannerAgent(BaseAgent):
    name = "scanner"
    def __init__(self, timeout=10):
        self.timeout = timeout
    def analyze(self, token_address, context):
        now = time.time()
        try:
            r = requests.get(DEX_URL + token_address, timeout=self.timeout)
            if r.status_code == 429:
                return AgentFinding(agent=self.name, status="ERROR", error="dexscreener 429 rate limit",
                    sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        pairs = [p for p in (data.get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
        if not pairs:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                warnings=["no solana pairs found on dexscreener"],
                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        best = max(pairs, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0)
        scores = pair_to_scores(best)
        findings = ["pair=%s dex=%s liq=$%s vol24=$%s" % (
            scores["pair_address"], best.get("dexId", ""), scores["liquidity_usd"], scores["volume_24h_usd"])]
        return AgentFinding(agent=self.name, status="OK", scores=scores, findings=findings,
            sources=[SourceMeta("dexscreener", now, DataStatus.LIVE.value, 1.0)])
'''
FILES["agents/safety_agent.py"] = '''# Safety Agent — RugCheck report. FIXES legacy pools.add() TypeError (safe str coercion).
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import clamp

RUG_URL = "https://api.rugcheck.xyz/v1/tokens/%s/report"
_MISSING = object()

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def extract_pool_addresses(report):
    pools = set()
    for m in (report.get("markets") or []):
        if not isinstance(m, dict):
            continue
        for k in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount"):
            v = m.get(k)
            if isinstance(v, dict):
                v = v.get("address") or v.get("pubkey") or ""
            if isinstance(v, (list, tuple, set, dict)) or v is None:
                continue
            s = str(v).strip()
            if s:
                pools.add(s)
    return pools

def report_to_scores(report):
    mr = report.get("mintAuthority", _MISSING)
    fr = report.get("freezeAuthority", _MISSING)
    mint = None if mr is _MISSING else bool(mr)
    freeze = None if fr is _MISSING else bool(fr)
    pcts = []
    for h in (report.get("topHolders") or [])[:10]:
        if isinstance(h, dict):
            p = _f(h.get("pct"))
            if p is not None:
                pcts.append(p)
    top10 = sum(pcts) if pcts else None
    lps = []
    for m in (report.get("markets") or []):
        if isinstance(m, dict):
            lp = m.get("lp") or {}
            if isinstance(lp, dict):
                v = _f(lp.get("lpLockedPct"))
                if v is not None:
                    lps.append(v)
    lpmax = max(lps) if lps else None
    hd = clamp(100.0 - top10) if top10 is not None else None
    risks = report.get("risks") or []
    if mint is None or freeze is None:
        ts = None
    else:
        s = 100.0
        if mint:
            s -= 40
        if freeze:
            s -= 40
        s -= min(30.0, 5.0 * len(risks))
        if lpmax is not None and lpmax < 80:
            s -= 15
        if top10 is not None and top10 > 45:
            s -= 15
        ts = clamp(s)
    return {
        "mint_enabled": mint,
        "freeze_enabled": freeze,
        "top10_pct": top10,
        "lp_locked_pct": lpmax,
        "holder_distribution": hd,
        "token_safety": ts,
        "rugcheck_risk_count": len(risks),
        "pool_addresses": sorted(extract_pool_addresses(report)),
    }

class SafetyAgent(BaseAgent):
    name = "safety"
    def __init__(self, timeout=10):
        self.timeout = timeout
    def analyze(self, token_address, context):
        now = time.time()
        try:
            r = requests.get(RUG_URL % token_address, timeout=self.timeout)
            if r.status_code == 429:
                return AgentFinding(agent=self.name, status="ERROR", error="rugcheck 429 rate limit",
                    sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
            r.raise_for_status()
            report = r.json()
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
        if not isinstance(report, dict):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                warnings=["unexpected rugcheck payload"],
                sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
        scores = report_to_scores(report)
        warnings = []
        for rk in (report.get("risks") or []):
            if isinstance(rk, dict) and rk.get("name"):
                warnings.append("rugcheck: %s" % rk["name"])
        warnings.append("price_impact: not estimated yet (Liquidity Agent pending)")
        findings = ["mint=%s freeze=%s lp_locked=%s top10=%s risks=%s" % (
            scores["mint_enabled"], scores["freeze_enabled"], scores["lp_locked_pct"],
            scores["top10_pct"], scores["rugcheck_risk_count"])]
        return AgentFinding(agent=self.name, status="OK", scores=scores, findings=findings, warnings=warnings,
            sources=[SourceMeta("rugcheck", now, DataStatus.LIVE.value, 1.0)])
'''
FILES["brain4/cli.py"] = '''# CLI: python -m brain4.cli <solana_token_mint> [--json]  (SHADOW mode, no execution)
import json, sys
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.scanner_agent import ScannerAgent
from agents.safety_agent import SafetyAgent

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        print("usage: python -m brain4.cli <solana_token_mint> [--json]")
        return 2
    mint = argv[0].strip()
    as_json = "--json" in argv
    reg = AgentRegistry()
    reg.register(ScannerAgent())
    reg.register(SafetyAgent())
    d = DecisionEngine(reg).analyze(mint)
    if as_json:
        print(json.dumps(d.to_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        print("=== Trading Brain v4.0 [%s] ===" % d.trading_mode)
        print("Token: %s  %s" % (d.symbol or "?", d.token_address))
        print("Decision: %s" % d.decision)
        print("Opportunity: %s (%s) | Risk: %s (%s) | Confidence: %s" % (
            d.opportunity_score, d.opportunity_category, d.risk_score, d.risk_level, d.confidence))
        print("Market: %s | Data quality: %s | Freshness: %ss" % (
            d.market_condition, d.data_quality, d.data_freshness_sec))
        print("Risk Gate: %s" % d.risk_gate)
        if d.warnings:
            print("Warnings:")
            for w in d.warnings[:8]:
                print("  - %s" % w)
        print("Explanation: %s" % d.explanation)
        print("Full log: v4_decision_log.jsonl (decision_id=%s)" % d.decision_id)
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''
FILES["tests/test_v4_agents.py"] = '''# Phase B1 — offline agent tests (no network). Pure helpers + engine integration.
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
'''

B1_DOC = '''

## Phase B1 — real data agents + CLI (app.py still untouched)
- agents/scanner_agent.py — DexScreener single-token snapshot; pair_to_scores() pure/testable.
- agents/safety_agent.py — RugCheck report; FIXES legacy pools.add() TypeError via safe str coercion;
  missing mint/freeze authority -> None -> Risk Gate FAIL-CLOSED (unknown != safe).
- brain4/cli.py — python -m brain4.cli <mint> [--json]; real analysis in SHADOW mode.
- tests/test_v4_agents.py — offline tests (pool fix, helpers, engine integration).
- price_impact not estimated yet (Liquidity Agent pending) -> warning, never fabricated.
- Next B2: API v4 blueprint + guarded app.py patch + SQL migration 001 + Postgres persistence.
'''

def main():
    if not os.path.isfile("app.py") or not os.path.isfile("memecoin_desk.py"):
        sys.exit("ERROR: run from repo root (memecoin-desk)")
    target = "feature/trading-brain-v4-foundation"
    br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    if br != target:
        r = subprocess.run(["git", "checkout", "-b", target], capture_output=True, text=True)
        if r.returncode != 0:
            r = subprocess.run(["git", "checkout", target], capture_output=True, text=True)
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
    tp = "tests/test_v4_foundation.py"
    if os.path.exists(tp):
        s = open(tp, encoding="utf-8").read()
        old = '            ast.parse(open(os.path.join(ROOT,name),encoding="utf-8").read())'
        new = '            with open(os.path.join(ROOT,name),encoding="utf-8") as fh:' + chr(10) + '                ast.parse(fh.read())'
        if old in s:
            with open(tp, "w", encoding="utf-8") as fh:
                fh.write(s.replace(old, new))
            print("patched:", tp, "(ResourceWarning fix)")
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        s = open(dp, encoding="utf-8").read()
        if "## Phase B1" not in s:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write(B1_DOC)
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
