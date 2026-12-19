# CLI: python -m learning.strategylab [list|propose|backtest|approve|rollback]
import json, sys, os
from learning import backtest, collector, strategy_store as store
from brain4.decision_engine import LOG_PATH

def _report():
    if os.path.exists("learning_report.json"):
        try:
            with open("learning_report.json", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {"evaluations": []}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv) or ["list"]
    cmd = argv[0]
    if cmd == "list":
        for v in store.list_versions():
            print("%-10s %-11s %s" % (v["version"], v["status"], v.get("note", "")))
        return 0
    if cmd == "propose":
        if "--weights" not in argv:
            print("usage: propose --weights '{...}' [--note ...]"); return 2
        w = json.loads(argv[argv.index("--weights") + 1])
        note = argv[argv.index("--note") + 1] if "--note" in argv else ""
        print("proposed:", store.propose(w, note=note)); return 0
    if cmd == "backtest":
        if "--version" not in argv:
            print("usage: backtest --version vX"); return 2
        cand = store.get(argv[argv.index("--version") + 1])
        if not cand:
            print("unknown version"); return 2
        act = store.get_active()
        evals = _report().get("evaluations", [])
        decs = {d["decision_id"]: d for d in collector.load_jsonl(LOG_PATH)}
        cs = backtest.stats(evals, decs, cand["weights"], cand["thresholds"])
        ac = backtest.stats(evals, decs, act["weights"], act["thresholds"])
        wf = backtest.walk_forward(evals, decs, cand["weights"], act["weights"],
                                   cand["thresholds"], act["thresholds"])
        print("=== Backtest %s vs active %s ===" % (cand["version"], act["version"]))
        print("candidate:", json.dumps(cs))
        print("active   :", json.dumps(ac))
        if wf:
            print("walk-forward in-sample :", json.dumps(wf["in_sample"]))
            print("walk-forward out-sample:", json.dumps(wf["out_of_sample"]))
        print("OVERFIT RISK:", "YES — do NOT approve" if backtest.overfit_flag(wf) else "not detected")
        print("Approve manually only: python -m learning.strategylab approve %s" % cand["version"])
        return 0
    if cmd in ("approve", "rollback"):
        if len(argv) < 2:
            print("usage: %s <version>" % cmd); return 2
        print(store.approve(argv[1]) if cmd == "approve" else store.rollback(argv[1]))
        return 0
    print("usage: list|propose|backtest|approve|rollback"); return 2

if __name__ == "__main__":
    sys.exit(main())
