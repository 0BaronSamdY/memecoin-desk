# Daily/weekly monitoring digest for the 30-day PAPER period.
import json, os, sys, time
from learning import collector
from brain4.decision_engine import LOG_PATH

MON_DIR = "monitoring"
DAILY = os.path.join(MON_DIR, "daily_log.jsonl")

def _today():
    return time.strftime("%Y-%m-%d")

def _load_daily():
    return collector.load_jsonl(DAILY)

def _active_version():
    try:
        from learning import strategy_store as store
        return (store.get_active() or {}).get("version")
    except Exception:
        return None

def daily(force=False):
    os.makedirs(MON_DIR, exist_ok=True)
    today = _today()
    existing = _load_daily()
    if any(r.get("date") == today for r in existing) and not force:
        return existing[-1]
    decisions = collector.load_jsonl(LOG_PATH)
    trades = collector.load_jsonl("paper2_trades.jsonl")
    from execution.paper_portfolio import PaperPortfolio
    pf = PaperPortfolio()
    s = pf.summary()
    today_dec = [d for d in decisions if time.strftime("%Y-%m-%d", time.localtime(d.get("timestamp") or 0)) == today]
    by_status = {}
    for d in today_dec:
        by_status[d.get("decision")] = by_status.get(d.get("decision"), 0) + 1
    rel = collector.agent_reliability(decisions[-50:])
    rec = {"date": today, "ts": time.time(), "decisions_today": len(today_dec),
           "by_status": by_status, "paper": s, "agent_reliability": rel,
           "strategy_active": _active_version()}
    with open(DAILY, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + chr(10))
    return rec

def weekly():
    rows = _load_daily()[-7:]
    out = {"days": len(rows), "rows": rows}
    if rows:
        eq0 = rows[0].get("paper", {}).get("equity")
        eq1 = rows[-1].get("paper", {}).get("equity")
        out["equity_delta"] = round((eq1 or 0) - (eq0 or 0), 4)
        out["realized"] = rows[-1].get("paper", {}).get("realized_pnl")
        out["max_dd"] = rows[-1].get("paper", {}).get("max_drawdown_pct")
    from learning import evaluate as ev, backtest, strategy_store as store
    ev.main(["--horizon", "24", "--limit", "50"])
    evals = []
    if os.path.exists("learning_report.json"):
        with open("learning_report.json", encoding="utf-8") as fh:
            evals = json.load(fh).get("evaluations", [])
    decs = {d["decision_id"]: d for d in collector.load_jsonl(LOG_PATH)}
    act = store.get_active()
    out["active"] = {"version": act["version"],
                     "stats": backtest.stats(evals, decs, act["weights"], act["thresholds"])}
    out["candidates"] = []
    for c in store.list_versions():
        if c["status"] != "candidate":
            continue
        wf = backtest.walk_forward(evals, decs, c["weights"], act["weights"], c["thresholds"], act["thresholds"])
        out["candidates"].append({"version": c["version"],
                                  "stats": backtest.stats(evals, decs, c["weights"], c["thresholds"]),
                                  "overfit": backtest.overfit_flag(wf)})
    return out

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--weekly" in argv:
        w = weekly()
        print(json.dumps(w, ensure_ascii=False, indent=2, default=str))
        print("Reminder: approve/rollback ONLY manually after clean walk-forward.")
        return 0
    rec = daily(force=("--force" in argv))
    print(json.dumps(rec, ensure_ascii=False, indent=2, default=str))
    return 0

if __name__ == "__main__":
    sys.exit(main())
