#!/usr/bin/env python3
# Sprint 4C — Smart Scanner: discovery + pipeline scan (SHADOW), optional gated paper handoff.
import os, sys, subprocess

FILES = {}
FILES["brain4/smart_scanner.py"] = '''# Smart Scanner (Sprint 4C) — discover Solana candidates, run agent pipeline, rank (SHADOW).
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
        out.append(d)
        if pause:
            time.sleep(pause)
    return out

def _scanner_scores(decision):
    for f in (decision.agent_findings or []):
        if f.get("agent") == "scanner":
            return f.get("scores") or {}
    return {}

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
'''
FILES["tests/test_v4_scanner.py"] = '''# Sprint 4C — Smart Scanner tests (offline, injected network/engine).
import types, unittest
from brain4 import smart_scanner as ss

class FakeResp:
    def __init__(s, status, payload):
        s.status_code = status; s._p = payload
    def json(s):
        return s._p

def _d(sym, opp, gate="PASS"):
    return types.SimpleNamespace(symbol=sym, opportunity_score=opp, risk_score=0.0,
        confidence=0.9, risk_gate=gate, decision="BUY_CANDIDATE", token_address="t" + sym, agent_findings=[])

class TestDiscover(unittest.TestCase):
    def test_fallback_on_error(self):
        old = ss.requests
        def boom(*a, **k):
            raise RuntimeError("net")
        ss.requests = types.SimpleNamespace(get=boom)
        try:
            m = ss.discover(limit=5)
        finally:
            ss.requests = old
        self.assertIn(ss.DEFAULT_WATCH[0], m)
    def test_solana_only_and_limit(self):
        payload = [{"chainId": "solana", "tokenAddress": "A1"}, {"chainId": "eth", "tokenAddress": "E1"},
                   {"chainId": "solana", "tokenAddress": "A2"}, {"chainId": "solana", "tokenAddress": "A3"}]
        old = ss.requests
        ss.requests = types.SimpleNamespace(get=lambda *a, **k: FakeResp(200, payload))
        try:
            m = ss.discover(limit=2, include_watch=False)
        finally:
            ss.requests = old
        self.assertEqual(m, ["A1", "A2"])

class TestRankScan(unittest.TestCase):
    def test_rank_sorts_and_filters(self):
        r = ss.rank([_d("a", 50), _d("b", 80), _d("c", 30)], 40)
        self.assertEqual([x.symbol for x in r], ["b", "a"])
    def test_scan_injected(self):
        eng = types.SimpleNamespace(analyze=lambda m: _d("d" + m, 70))
        out = ss.scan(limit=2, discover_fn=lambda lim: ["m1", "m2"], engine=eng)
        self.assertEqual(len(out), 2)
    def test_scan_skips_errors(self):
        def bad(m):
            if m == "m1":
                raise RuntimeError("x")
            return _d("ok", 60)
        eng = types.SimpleNamespace(analyze=bad)
        out = ss.scan(limit=2, discover_fn=lambda lim: ["m1", "m2"], engine=eng)
        self.assertEqual(len(out), 1)

if __name__ == "__main__":
    unittest.main()
'''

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
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Sprint 4C" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 4C — Smart Scanner\n'
                         '- brain4/smart_scanner.py — DexScreener token-profiles discovery + watchlist fallback; pipeline scan (SHADOW); rank by opportunity.\n'
                         '- --paper handoff only when V4_PAPER_EXEC=true; SCAN_PAUSE rate-limit courtesy.\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
