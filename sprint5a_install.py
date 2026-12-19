#!/usr/bin/env python3
# Sprint 5A — Self-Learning COLLECT+EVALUATE (read-only analysis). No strategy auto-changes.
import os, sys, subprocess

FILES = {}
FILES["learning/__init__.py"] = "# v4 self-learning package\n"
FILES["learning/outcomes.py"] = '''# Outcome labeling + summary math for self-learning (pure, testable).
BUY_TYPES = {"BUY_CANDIDATE", "STRONG_BUY_CANDIDATE"}
REJECT_TYPES = {"REJECT"}

def forward_return(price_at, price_now):
    if not price_at or price_at <= 0 or price_now is None or price_now <= 0:
        return None
    return (price_now - price_at) / price_at * 100.0

def label_decision(status, fwd, win_threshold=5.0):
    if fwd is None:
        return "UNKNOWN"
    if status in BUY_TYPES:
        if fwd >= win_threshold:
            return "WIN"
        if fwd < 0:
            return "FALSE_POSITIVE"
        return "NEUTRAL"
    if status in REJECT_TYPES:
        if fwd <= 0:
            return "CORRECT_REJECT"
        if fwd >= win_threshold:
            return "FALSE_NEGATIVE"
        return "NEUTRAL"
    return "NEUTRAL"

def summarize(evals):
    evaluated = [e for e in evals if e.get("label") not in (None, "UNKNOWN")]
    buy = [e for e in evaluated if e.get("kind") == "buy"]
    wins = sum(1 for e in buy if e["label"] == "WIN")
    fps = sum(1 for e in buy if e["label"] == "FALSE_POSITIVE")
    fns = sum(1 for e in evaluated if e["label"] == "FALSE_NEGATIVE")
    corr = sum(1 for e in evaluated if e["label"] in ("WIN", "CORRECT_REJECT"))
    by_strat = {}
    for e in evaluated:
        v = e.get("strategy_version") or "unknown"
        b = by_strat.setdefault(v, {"n": 0, "wins": 0})
        b["n"] += 1
        if e["label"] == "WIN":
            b["wins"] += 1
    return {"total": len(evals), "evaluated": len(evaluated), "buy_evaluated": len(buy),
            "wins": wins, "false_positives": fps, "false_negatives": fns,
            "win_rate": round(wins / len(buy), 3) if buy else None,
            "accuracy": round(corr / len(evaluated), 3) if evaluated else None,
            "by_strategy": by_strat}
'''
FILES["learning/collector.py"] = '''# Collect decision outcomes from SHADOW log + PAPER trades (read-only).
import json, os, time
from learning.outcomes import forward_return, label_decision, BUY_TYPES, REJECT_TYPES

def load_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
    return out

def price_at_decision(dec):
    for f in (dec.get("agent_findings") or []):
        if f.get("agent") == "scanner":
            p = (f.get("scores") or {}).get("price_usd")
            if p:
                return float(p)
    return None

def collect_shadow(decisions, fetch_price, horizon_sec, now=None, win_threshold=5.0):
    now = now or time.time()
    out = []
    for d in decisions:
        ts = d.get("timestamp") or 0
        if (now - ts) < horizon_sec:
            continue
        p0 = price_at_decision(d)
        if not p0:
            continue
        p1 = fetch_price(d.get("token_address"))
        fwd = forward_return(p0, p1)
        st = d.get("decision")
        out.append({"decision_id": d.get("decision_id"), "token": d.get("token_address"),
                    "symbol": d.get("symbol"), "status": st, "source": "SHADOW",
                    "horizon_sec": horizon_sec, "price_at": p0, "price_now": p1,
                    "forward_return_pct": fwd, "label": label_decision(st, fwd, win_threshold),
                    "kind": ("buy" if st in BUY_TYPES else "reject" if st in REJECT_TYPES else "other"),
                    "strategy_version": d.get("strategy_version")})
    return out

def collect_paper(trades):
    opens = {}; out = []
    for t in trades:
        if t.get("kind") == "OPEN":
            opens[t.get("position_id")] = t
        elif t.get("kind") == "CLOSE":
            o = opens.get(t.get("position_id"))
            pnl = t.get("realized_pnl") or 0.0
            lab = "WIN" if pnl > 0 else ("FALSE_POSITIVE" if pnl < 0 else "NEUTRAL")
            out.append({"position_id": t.get("position_id"), "symbol": t.get("symbol"),
                        "source": "PAPER", "realized_pnl": pnl, "return_pct": t.get("return_pct"),
                        "label": lab, "kind": "buy",
                        "status": (o or {}).get("decision", "BUY_CANDIDATE"),
                        "strategy_version": "paper"})
    return out

def agent_reliability(decisions):
    stats = {}
    for d in decisions:
        for f in (d.get("agent_findings") or []):
            a = f.get("agent"); st = f.get("status")
            s = stats.setdefault(a, {"OK": 0, "ERROR": 0, "INSUFFICIENT_DATA": 0})
            s[st] = s.get(st, 0) + 1
    return stats
'''
FILES["learning/evaluate.py"] = '''# CLI: python -m learning.evaluate [--horizon HOURS] [--limit N]  (read-only)
import json, sys, time
from brain4.decision_engine import LOG_PATH
from learning import collector, outcomes

def fetch_factory():
    from agents.scanner_agent import ScannerAgent
    ag = ScannerAgent()
    def f(mint):
        r = ag.safe_run(mint, {})
        if r.status != "OK":
            return None
        return (r.scores or {}).get("price_usd")
    return f

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    horizon = 6 * 3600; limit = 20
    i = 0
    while i < len(argv):
        if argv[i] == "--horizon" and i + 1 < len(argv):
            horizon = float(argv[i + 1]) * 3600; i += 2; continue
        if argv[i] == "--limit" and i + 1 < len(argv):
            limit = int(argv[i + 1]); i += 2; continue
        i += 1
    decisions = collector.load_jsonl(LOG_PATH)[-limit * 4:]
    trades = collector.load_jsonl("paper2_trades.jsonl")
    shadow = collector.collect_shadow(decisions, fetch_factory(), horizon)
    paper = collector.collect_paper(trades)
    evals = shadow + paper
    rep = {"generated_at": time.time(), "horizon_sec": horizon, "evaluations": evals,
           "summary": outcomes.summarize(evals),
           "agent_reliability": collector.agent_reliability(decisions)}
    with open("learning_report.json", "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2, default=str)
    s = rep["summary"]
    print("=== Self-Learning report (read-only) ===")
    print("evaluated=%d wins=%d false_pos=%d false_neg=%d win_rate=%s accuracy=%s" % (
        s["evaluated"], s["wins"], s["false_positives"], s["false_negatives"], s["win_rate"], s["accuracy"]))
    print("shadow=%d paper=%d | report: learning_report.json" % (len(shadow), len(paper)))
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''
FILES["tests/test_v5_learning.py"] = '''# Sprint 5A — self-learning COLLECT/EVALUATE tests (offline).
import json, os, tempfile, time, unittest
from learning import collector, outcomes as oc

class TestOutcomes(unittest.TestCase):
    def test_forward_return(self):
        self.assertAlmostEqual(oc.forward_return(1.0, 1.1), 10.0)
        self.assertIsNone(oc.forward_return(0, 1.0))
        self.assertIsNone(oc.forward_return(1.0, None))
    def test_label_buy(self):
        self.assertEqual(oc.label_decision("BUY_CANDIDATE", 8.0), "WIN")
        self.assertEqual(oc.label_decision("STRONG_BUY_CANDIDATE", -3.0), "FALSE_POSITIVE")
        self.assertEqual(oc.label_decision("BUY_CANDIDATE", 2.0), "NEUTRAL")
    def test_label_reject(self):
        self.assertEqual(oc.label_decision("REJECT", -2.0), "CORRECT_REJECT")
        self.assertEqual(oc.label_decision("REJECT", 9.0), "FALSE_NEGATIVE")
    def test_summarize(self):
        ev = [{"label": "WIN", "kind": "buy", "strategy_version": "v1"},
              {"label": "FALSE_POSITIVE", "kind": "buy", "strategy_version": "v1"},
              {"label": "CORRECT_REJECT", "kind": "reject", "strategy_version": "v1"},
              {"label": "FALSE_NEGATIVE", "kind": "reject", "strategy_version": "v1"},
              {"label": "UNKNOWN", "kind": "buy", "strategy_version": "v1"}]
        s = oc.summarize(ev)
        self.assertEqual(s["evaluated"], 4)
        self.assertEqual(s["wins"], 1)
        self.assertEqual(s["false_positives"], 1)
        self.assertEqual(s["false_negatives"], 1)
        self.assertAlmostEqual(s["win_rate"], 0.5)
        self.assertAlmostEqual(s["accuracy"], 0.5)

class TestCollector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
    def tearDown(self):
        self.tmp.cleanup()
    def _w(self, name, rows):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + chr(10))
            fh.write("not-json-line" + chr(10))
        return p
    def test_load_jsonl_skips_bad(self):
        p = self._w("a.jsonl", [{"x": 1}])
        self.assertEqual(collector.load_jsonl(p), [{"x": 1}])
    def test_collect_paper_join(self):
        p = self._w("t.jsonl", [
            {"kind": "OPEN", "position_id": "p1", "symbol": "B", "decision": "BUY_CANDIDATE"},
            {"kind": "CLOSE", "position_id": "p1", "symbol": "B", "realized_pnl": 5.0, "return_pct": 5},
            {"kind": "CLOSE", "position_id": "p2", "symbol": "X", "realized_pnl": -2.0}])
        out = collector.collect_paper(collector.load_jsonl(p))
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["label"], "WIN")
        self.assertEqual(out[1]["label"], "FALSE_POSITIVE")
    def test_collect_shadow(self):
        now = time.time()
        dec = [{"decision_id": "d1", "token": "T", "symbol": "B", "timestamp": now - 99999,
                "decision": "BUY_CANDIDATE", "strategy_version": "v1",
                "agent_findings": [{"agent": "scanner", "scores": {"price_usd": 1.0}}]},
               {"decision_id": "d2", "token": "T2", "symbol": "R", "timestamp": now,
                "decision": "REJECT", "agent_findings": [{"agent": "scanner", "scores": {"price_usd": 1.0}}]}]
        prices = {"T": 1.2, "T2": 1.0}
        out = collector.collect_shadow(dec, lambda m: prices.get(m), horizon_sec=3600, now=now)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["label"], "WIN")
    def test_agent_reliability(self):
        dec = [{"agent_findings": [{"agent": "scanner", "status": "OK"}, {"agent": "whale", "status": "INSUFFICIENT_DATA"}]},
               {"agent_findings": [{"agent": "scanner", "status": "ERROR"}]}]
        r = collector.agent_reliability(dec)
        self.assertEqual(r["scanner"]["OK"], 1)
        self.assertEqual(r["scanner"]["ERROR"], 1)
        self.assertEqual(r["whale"]["INSUFFICIENT_DATA"], 1)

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
        if "# Sprint 5A" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 5A — Self-Learning COLLECT+EVALUATE (read-only)\n'
                         '- learning/outcomes.py — forward-return + WIN/FALSE_POSITIVE/FALSE_NEGATIVE/CORRECT_REJECT labeling + summary.\n'
                         '- learning/collector.py — join SHADOW log + PAPER trades to outcomes; agent reliability.\n'
                         '- learning/evaluate.py — writes learning_report.json; no strategy auto-change.\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
