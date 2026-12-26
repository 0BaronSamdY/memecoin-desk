# Smart Scanner (Sprint 4C) — discover Solana candidates, run agent pipeline, rank (SHADOW).
# Optional paper handoff only when V4_PAPER_EXEC=true AND --paper passed. Never auto-executes.
import sys, time
import requests
from brain4 import runtime
from core import feature_flags as FF

PROFILES_URL = "https://api.dexscreener.com/token-profiles/latest/v1"
SCAN_PAUSE = 1.0
DEFAULT_WATCH = [
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr",
]

def _num(v, d=0.0):
    try:
        if v is None:
            return d
        return float(v)
    except (TypeError, ValueError):
        return d

def discover(limit=10, timeout=10, include_watch=True):
    mints = []
    try:
        r = requests.get(PROFILES_URL, timeout=timeout)
        if r.status_code == 200:
            for item in (r.json() or []):
                if isinstance(item, dict) and item.get("chainId") == "solana":
                    m = item.get("tokenAddress")
                    if m and m not in mints:
                        mints.append(m)
                if len(mints) >= limit:
                    break
    except Exception:
        pass
    if include_watch:
        for m in DEFAULT_WATCH:
            if m not in mints:
                mints.append(m)
    return mints[:max(limit, len(DEFAULT_WATCH))]

def rank(results, min_opportunity=0.0):
    out = [d for d in results if _num(d.opportunity_score, 0) >= min_opportunity]
    out.sort(key=lambda d: _num(d.opportunity_score, 0), reverse=True)
    return out

def scan(limit=10, min_opportunity=0.0, discover_fn=None, engine=None, pause=0.0, log_path=None):
    df = discover_fn or (lambda lim: discover(lim))
    eng = engine or runtime.build_engine(log_path=log_path)
    out = []
    for mint in df(limit):
        try:
            d = eng.analyze(mint)
        except Exception:
            continue
        if _quality_block(d):
            d.risk_gate = "BLOCK"
            d.decision = "REJECT"
        out.append(d)
        if pause:
            time.sleep(pause)
    return out

def _scanner_scores(decision):
    for f in (decision.agent_findings or []):
        if f.get("agent") == "scanner":
            return f.get("scores") or {}
    return {}


MIN_LIQ_USD = 50000.0
MAX_PUMP_H1 = 30.0
MIN_AGE_H = 24.0

def _quality_block(d):
    sc = _scanner_scores(d)
    liq = _num(sc.get("liquidity_usd", sc.get("liquidity")), None)
    if liq is not None and liq < MIN_LIQ_USD:
        return "low_liquidity"
    pump = _num(sc.get("price_change_h1", sc.get("h1_change", sc.get("change_h1"))), None)
    if pump is not None and pump > MAX_PUMP_H1:
        return "chasing_pump"
    age = _num(sc.get("age_hours", sc.get("pair_age_hours", sc.get("age_h"))), None)
    if age is not None and age < MIN_AGE_H:
        return "too_young"
    for f in (d.agent_findings or []):
        if f.get("agent") == "safety" and f.get("status") not in ("OK", None):
            return "safety_not_ok"
    return None

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    limit = 5; minopp = 0.0; paper = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--limit" and i + 1 < len(argv):
            limit = int(argv[i + 1]); i += 2; continue
        if a == "--min" and i + 1 < len(argv):
            minopp = float(argv[i + 1]); i += 2; continue
        if a == "--paper":
            paper = True; i += 1; continue
        i += 1
    results = scan(limit=limit, min_opportunity=minopp, pause=SCAN_PAUSE)
    ranked = rank(results, minopp)
    print("=== Smart Scanner (SHADOW) === candidates=%d ranked=%d" % (len(results), len(ranked)))
    for d in ranked:
        print("%-10s opp=%6.2f risk=%5.1f conf=%4.2f gate=%-18s %s" % (
            (d.symbol or "?")[:10], _num(d.opportunity_score), _num(d.risk_score),
            _num(d.confidence), d.risk_gate, d.decision))
    if paper:
        if not FF.V4_PAPER_EXEC:
            print("--paper requires V4_PAPER_EXEC=true; execution skipped.")
        else:
            from execution.paper_portfolio import PaperPortfolio
            pf = PaperPortfolio()
            for d in ranked[:3]:
                sc = _scanner_scores(d)
                r = pf.open_position(d, sc.get("price_usd"), sc.get("liquidity_usd"), price_ts=time.time())
                print("open %s ok=%s %s" % (d.symbol, r.get("ok"), r.get("reason", "")))
            print("portfolio:", pf.summary())
    return 0

if __name__ == "__main__":
    sys.exit(main())
