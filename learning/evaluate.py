# CLI: python -m learning.evaluate [--horizon HOURS] [--limit N]  (read-only)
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
