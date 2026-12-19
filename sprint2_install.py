#!/usr/bin/env python3
# Sprint 2 installer — 6 new agents + runtime wiring. Additive; core v3.3 untouched.
import os, sys, subprocess

FILES = {}
FILES["agents/momentum_agent.py"] = '''# Momentum Agent — refined momentum from Scanner data (no extra HTTP).
from agents.base import BaseAgent
from brain4.models import AgentFinding
from brain4.scoring_engine import normalize, clamp

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def compute_momentum(scores):
    h1 = _f(scores.get("price_change_h1"))
    h6 = _f(scores.get("price_change_h6"))
    m5 = _f(scores.get("price_change_m5"))
    buys = _f(scores.get("buys_h1")) or 0.0
    sells = _f(scores.get("sells_h1")) or 0.0
    total = buys + sells
    bp = (buys / total * 100.0) if total > 0 else None
    pm = normalize(h1, -20, 40)
    signs = [x for x in (m5, h1, h6) if x is not None]
    if len(signs) >= 2 and all(x > 0 for x in signs):
        align = 100.0
    elif len(signs) >= 2 and all(x < 0 for x in signs):
        align = 0.0
    else:
        align = 50.0
    parts = []
    if pm is not None:
        parts.append((0.5, pm))
    if bp is not None:
        parts.append((0.3, bp))
    parts.append((0.2, align))
    wsum = sum(w for w, _ in parts)
    momentum = clamp(sum(w * v for w, v in parts) / wsum) if wsum else None
    fading = bool(h1 is not None and h6 is not None and h6 > 0 and h1 < h6 * 0.5)
    return {"momentum": momentum, "buy_pressure_h1": bp, "alignment": align, "momentum_fading": fading}

class MomentumAgent(BaseAgent):
    name = "momentum"
    def analyze(self, token_address, context):
        sc = (context or {}).get("scanner") or {}
        if not sc:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["scanner data unavailable for momentum"])
        m = compute_momentum(sc)
        warns = []
        if m["momentum_fading"]:
            warns.append("momentum fading: h1 weaker than h6")
        return AgentFinding(agent=self.name, status="OK", scores=m,
                            findings=["momentum=%s buy_pressure=%s align=%s" % (
                                m["momentum"], m["buy_pressure_h1"], m["alignment"])],
                            warnings=warns)
'''
FILES["agents/liquidity_agent.py"] = '''# Liquidity Agent — AMM constant-product impact ESTIMATE + depth/volume score.
from agents.base import BaseAgent
from brain4.models import AgentFinding
from brain4.scoring_engine import normalize, clamp

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def estimate_price_impact_pct(liquidity_usd, trade_usd):
    # Constant-product estimate; DexScreener liquidity ~ total pool TVL, one side ~ liq/2.
    if liquidity_usd is None or liquidity_usd <= 0 or trade_usd is None or trade_usd <= 0:
        return None
    reserve = liquidity_usd / 2.0
    return clamp(100.0 * trade_usd / (reserve + trade_usd), 0.0, 100.0)

class LiquidityAgent(BaseAgent):
    name = "liquidity"
    def __init__(self, trade_usd=50.0):
        self.trade_usd = trade_usd
    def analyze(self, token_address, context):
        sc = (context or {}).get("scanner") or {}
        if not sc:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["scanner data unavailable for liquidity"])
        liq = _f(sc.get("liquidity_usd"))
        vol = _f(sc.get("volume_24h_usd"))
        impact = estimate_price_impact_pct(liq, self.trade_usd)
        liq_score = normalize(liq, 0, 100000)
        vol_score = normalize(vol, 0, 50000)
        if liq_score is not None and vol_score is not None:
            liq_combined = clamp(0.7 * liq_score + 0.3 * vol_score)
        else:
            liq_combined = liq_score if liq_score is not None else vol_score
        warns = ["price_impact is ESTIMATE (AMM x*y=k), not measured depth"]
        ratio = (vol / liq) if (liq and liq > 0 and vol is not None) else None
        if ratio is not None and ratio > 50:
            warns.append("volume/liquidity ratio %s unusually high (possible wash trading)" % round(ratio, 1))
        return AgentFinding(agent=self.name, status="OK",
                            scores={"liquidity": liq_combined, "price_impact_pct": impact,
                                    "liquidity_usd": liq, "volume_24h_usd": vol, "vol_liq_ratio": ratio},
                            findings=["liq=$%s vol24=$%s impact_est=%s%%" % (liq, vol, impact)],
                            warnings=warns)
'''
FILES["agents/market_agent.py"] = '''# Market Agent — broad market via SOL/USDC (DexScreener), TTL cache to respect rate limits.
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import normalize

SOL_MINT = "So11111111111111111111111111111111111111112"
DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/"
CACHE_TTL = 60.0

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def classify_market(h24, h6):
    if h6 is not None and abs(h6) >= 8:
        cond = "VOLATILE"
    elif h24 is not None and h24 > 2:
        cond = "UPTREND"
    elif h24 is not None and h24 < -2:
        cond = "DOWNTREND"
    elif h24 is not None:
        cond = "SIDEWAYS"
    else:
        cond = "UNKNOWN"
    trend = normalize(h24, -10, 10) if h24 is not None else normalize(h6, -8, 8)
    return cond, trend

class MarketAgent(BaseAgent):
    name = "market"
    def __init__(self, timeout=10, ttl=CACHE_TTL):
        self.timeout = timeout
        self.ttl = ttl
        self._cache = None
        self._cache_ts = 0.0
    def _fetch(self):
        r = requests.get(DEX_URL + SOL_MINT, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        pairs = [p for p in (data.get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
        if not pairs:
            return None
        return max(pairs, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0)
    def analyze(self, token_address, context):
        now = time.time()
        pair = None
        if self._cache is not None and (now - self._cache_ts) <= self.ttl:
            pair = self._cache
        else:
            try:
                pair = self._fetch()
                if pair is not None:
                    self._cache = pair
                    self._cache_ts = now
            except Exception as e:
                return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                                    sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        if pair is None:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no SOL market pair available"],
                                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        pc = pair.get("priceChange") or {}
        h24 = _f(pc.get("h24")); h6 = _f(pc.get("h6"))
        cond, trend = classify_market(h24, h6)
        age = now - self._cache_ts
        status = DataStatus.LIVE.value if age <= 5 else DataStatus.CACHED.value
        quality = 1.0 if status == DataStatus.LIVE.value else 0.9
        return AgentFinding(agent=self.name, status="OK",
                            scores={"market_trend": trend, "market_condition": cond,
                                    "sol_h24": h24, "sol_h6": h6},
                            findings=["SOL h24=%s h6=%s -> %s" % (h24, h6, cond)],
                            sources=[SourceMeta("dexscreener", self._cache_ts, status, quality)])
'''
FILES["agents/whale_agent.py"] = '''# Whale Agent — honest INSUFFICIENT_DATA until a verified smart-wallet source exists.
from agents.base import BaseAgent
from brain4.models import AgentFinding

class WhaleAgent(BaseAgent):
    name = "whale"
    def analyze(self, token_address, context):
        return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA", scores={},
                            findings=["no verified smart-wallet / whale source configured"],
                            warnings=["whale_activity: INSUFFICIENT_DATA (no verified source)"])
'''
FILES["agents/strategy_agent.py"] = '''# Strategy Agent — read-only legacy brain.json history; recommends only with sufficient sample.
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding

MIN_SAMPLE = 10

def summarize_history(data):
    wins = losses = 0
    def walk(o):
        nonlocal wins, losses
        if isinstance(o, dict):
            w = o.get("wins"); l = o.get("losses")
            if isinstance(w, (int, float)) and isinstance(l, (int, float)):
                wins += int(w); losses += int(l)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    total = wins + losses
    winrate = (wins / total) if total > 0 else None
    return {"wins": wins, "losses": losses, "total": total, "winrate": winrate}

class StrategyAgent(BaseAgent):
    name = "strategy"
    def __init__(self, brain_path="brain.json"):
        self.brain_path = brain_path
    def analyze(self, token_address, context):
        if not os.path.exists(self.brain_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no legacy brain.json history found"])
        try:
            with open(self.brain_path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        s = summarize_history(data)
        if s["total"] < MIN_SAMPLE:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA", scores=s,
                                warnings=["history sample %d < %d; no strategy recommendation" % (s["total"], MIN_SAMPLE)])
        wr = s["winrate"]
        if wr >= 0.55:
            rec, size = "momentum_follow", 1.0
        elif wr >= 0.45:
            rec, size = "cautious_momentum", 0.7
        else:
            rec, size = "defensive_watch", 0.5
        return AgentFinding(agent=self.name, status="OK",
                            scores={"historical_winrate": wr, "history_sample": s["total"],
                                    "recommended_strategy": rec, "size_coef_suggestion": size},
                            findings=["winrate=%s over %d trades -> %s (size_coef %s)" % (round(wr, 3), s["total"], rec, size)],
                            warnings=["recommendation only; active strategy NOT auto-changed"])
'''
FILES["agents/portfolio_agent.py"] = '''# Portfolio Agent — read-only paper_state.json; exposure/position checks (soft limits).
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding

MAX_OPEN_POSITIONS = 10
MAX_EXPOSURE_USD = 1000.0

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def summarize_positions(state):
    positions = []
    def walk(o):
        if isinstance(o, dict):
            if ("entry_price" in o or "entry" in o) and ("size" in o or "amount" in o or "qty" in o):
                positions.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(state)
    exposure = 0.0
    for p in positions:
        size = _f(p.get("size") or p.get("amount") or p.get("qty")) or 0.0
        entry = _f(p.get("entry_price") or p.get("entry")) or 0.0
        exposure += size * entry
    return {"open_positions": len(positions), "exposure_usd": exposure}

class PortfolioAgent(BaseAgent):
    name = "portfolio"
    def __init__(self, state_path="paper_state.json", max_positions=MAX_OPEN_POSITIONS, max_exposure=MAX_EXPOSURE_USD):
        self.state_path = state_path
        self.max_positions = max_positions
        self.max_exposure = max_exposure
    def analyze(self, token_address, context):
        if not os.path.exists(self.state_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no paper_state.json found (paper portfolio empty)"])
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                state = json.load(fh)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        s = summarize_positions(state)
        warns = []
        if s["open_positions"] >= self.max_positions:
            warns.append("open positions %d >= limit %d" % (s["open_positions"], self.max_positions))
        if s["exposure_usd"] >= self.max_exposure:
            warns.append("exposure $%s >= limit $%s" % (round(s["exposure_usd"], 2), self.max_exposure))
        return AgentFinding(agent=self.name, status="OK", scores=s,
                            findings=["open=%d exposure=$%s" % (s["open_positions"], round(s["exposure_usd"], 2))],
                            warnings=warns)
'''
FILES["brain4/runtime.py"] = '''# Shared runtime — single agent registry wiring for CLI and API (no duplicate processes).
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.scanner_agent import ScannerAgent
from agents.safety_agent import SafetyAgent
from agents.momentum_agent import MomentumAgent
from agents.liquidity_agent import LiquidityAgent
from agents.market_agent import MarketAgent
from agents.whale_agent import WhaleAgent
from agents.strategy_agent import StrategyAgent
from agents.portfolio_agent import PortfolioAgent

def build_registry():
    reg = AgentRegistry()
    reg.register(ScannerAgent())     # priority 0: fills context first
    reg.register(MomentumAgent())
    reg.register(LiquidityAgent())
    reg.register(MarketAgent())
    reg.register(SafetyAgent())
    reg.register(WhaleAgent())
    reg.register(StrategyAgent())
    reg.register(PortfolioAgent())
    return reg

def agent_names():
    return build_registry().names()

def build_engine(log_path=None):
    reg = build_registry()
    if log_path:
        return DecisionEngine(reg, log_path=log_path)
    return DecisionEngine(reg)
'''

NEW_API = '''# Memecoin Desk v4.0 API (Sprint 2). Additive blueprint; auth + rate limit; no execution.
import json, os, time
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from core import feature_flags as FF
from brain4 import runtime
from brain4.decision_engine import LOG_PATH

v4_bp = Blueprint("v4", __name__, url_prefix="/api/v4")
_ADMIN = "BaronSamday"
_rate = {}
_RATE_MAX = 6
_RATE_WINDOW = 60.0
_engine = None

def _get_engine():
    global _engine
    if _engine is None:
        _engine = runtime.build_engine()
    return _engine

def _is_admin():
    return getattr(current_user, "username", None) == _ADMIN

def _err(msg, code):
    return jsonify({"error": msg}), code

@v4_bp.get("/system/status")
@login_required
def system_status():
    return jsonify({
        "version": "v4.0-sprint2",
        "trading_mode": FF.TRADING_MODE,
        "live_enabled": FF.LIVE_TRADING_ENABLED,
        "shadow": FF.V4_SHADOW_MODE,
        "api_enabled": FF.V4_API_ENABLED,
        "agents": runtime.agent_names(),
    })

@v4_bp.get("/brain/agents")
@login_required
def brain_agents():
    return jsonify({"agents": [{"name": n} for n in runtime.agent_names()]})

@v4_bp.post("/brain/analyze")
@login_required
def brain_analyze():
    if not _is_admin():
        return _err("admin only", 403)
    if not FF.V4_BRAIN_ENABLED:
        return _err("v4 brain disabled", 503)
    data = request.get_json(silent=True) or {}
    mint = (data.get("token_address") or "").strip()
    if not mint or len(mint) < 32 or len(mint) > 64:
        return _err("invalid token_address", 400)
    user = getattr(current_user, "username", "?")
    now = time.time()
    hits = [t for t in _rate.get(user, []) if now - t < _RATE_WINDOW]
    if len(hits) >= _RATE_MAX:
        return _err("rate limit: max %d analyses/min" % _RATE_MAX, 429)
    hits.append(now); _rate[user] = hits
    try:
        d = _get_engine().analyze(mint)
        return jsonify(d.to_dict())
    except Exception as e:
        return _err("analysis failed: %s" % type(e).__name__, 500)

@v4_bp.get("/brain/decisions")
@login_required
def brain_decisions():
    try:
        limit = max(1, min(200, int(request.args.get("limit", 50))))
    except (TypeError, ValueError):
        limit = 50
    out = []
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as fh:
            lines = fh.read().strip().splitlines()
        for ln in lines[-limit:]:
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
    return jsonify({"count": len(out), "decisions": out})

@v4_bp.get("/brain/decisions/<decision_id>")
@login_required
def brain_decision(decision_id):
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    rec = json.loads(ln)
                except Exception:
                    continue
                if rec.get("decision_id") == decision_id:
                    return jsonify(rec)
    return _err("decision not found", 404)
'''

NEW_CLI = '''# CLI: python -m brain4.cli <solana_token_mint> [--json]  (SHADOW mode, no execution)
import json, sys
from brain4 import runtime

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        print("usage: python -m brain4.cli <solana_token_mint> [--json]")
        return 2
    mint = argv[0].strip()
    as_json = "--json" in argv
    d = runtime.build_engine().analyze(mint)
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
        print("Agents:")
        for f in d.agent_findings:
            print("  - %s: %s" % (f.get("agent"), f.get("status")))
        if d.warnings:
            print("Warnings:")
            for w in d.warnings[:10]:
                print("  - %s" % w)
        print("Explanation: %s" % d.explanation)
        print("Full log: v4_decision_log.jsonl (decision_id=%s)" % d.decision_id)
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''

SPRINT2_DOC = '''

# Sprint 2 — AI Agents (8 total)
- New: Momentum, Liquidity (AMM impact ESTIMATE), Market (SOL proxy, TTL cache), Whale (honest INSUFFICIENT_DATA),
  Strategy (read-only brain.json, min sample), Portfolio (read-only paper_state.json, soft limits).
- Scanner priority=0 fills shared context; other agents reuse it -> no duplicate HTTP per token.
- brain4/runtime.py — single wiring for CLI + API (no duplicate processes).
- AgentRegistry sorts by (priority, name) and shares context dict across agents.
- Whale stays INSUFFICIENT_DATA until a verified smart-wallet source exists; no fabricated data.
- Rollback: remove new agents + runtime.py; restore api_v4.py/cli.py from git.
'''

PATCHES = [
    ("agents/base.py", '    name = "base"\n', '    name = "base"\n    priority = 10\n'),
    ("agents/scanner_agent.py", '    name = "scanner"\n', '    name = "scanner"\n    priority = 0\n'),
    ("brain4/agent_registry.py",
     '    def run_all(self, token_address, context=None):\n        return [self._agents[n].safe_run(token_address, context or {}) for n in self.names()]\n',
     '    def run_all(self, token_address, context=None):\n        ctx = context if context is not None else {}\n        ordered = sorted(self._agents.values(), key=lambda a: (getattr(a, "priority", 10), a.name))\n        out = []\n        for a in ordered:\n            f = a.safe_run(token_address, ctx)\n            out.append(f)\n            if f.status == "OK" and f.scores:\n                ctx[a.name] = f.scores\n        return out\n'),
    ("brain4/decision_engine.py", 'findings=self.registry.run_all(token_address)', 'findings=self.registry.run_all(token_address, {})'),
    ("api_v4.py", '"agents": ["scanner", "safety"],', '"agents": runtime.agent_names(),'),
    ("tests/test_v4_api.py", 'self.assertEqual(api_v4.v4_bp.url_prefix, "/api/v4")',
     'self.assertEqual(api_v4.v4_bp.url_prefix, "/api/v4")\n        src = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()\n        self.assertIn("runtime.agent_names()", src)'),
]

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
    for path, content in (("api_v4.py", NEW_API), ("brain4/cli.py", NEW_CLI)):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        print("updated:", path)
    for path, old, new in PATCHES:
        if not os.path.exists(path):
            print("WARN missing:", path); continue
        s = open(path, encoding="utf-8").read()
        if new in s:
            print("already patched:", path); continue
        if old not in s:
            print("WARN patch target not found:", path); continue
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(s.replace(old, new, 1))
        print("patched:", path)
    if os.path.exists("docs/SPRINT1.md"):
        d = open("docs/SPRINT1.md", encoding="utf-8").read()
        if "# Sprint 2" not in d:
            with open("docs/SPRINT1.md", "a", encoding="utf-8") as fh:
                fh.write(SPRINT2_DOC)
            print("updated: docs/SPRINT1.md")
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
