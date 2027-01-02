# Autonomous training loop (SHADOW/PAPER only). NEVER enables LIVE.
import json, os, sys, time
from core import feature_flags as FF

STOP_FILE = "autonomy.stop"
LOG = os.path.join("monitoring", "autonomy.log.jsonl")
READINESS_FILE = "live_readiness.json"

def _log(rec):
    os.makedirs("monitoring", exist_ok=True)
    rec = dict(rec); rec["ts"] = time.time()
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, default=str) + chr(10))

def readiness(daily_rows, report):
    s = (report or {}).get("summary") or {}
    days = len(daily_rows or [])
    md = None
    if daily_rows:
        md = (daily_rows[-1].get("paper") or {}).get("max_drawdown_pct")
    checks = {
        "monitoring_days>=30": days >= 30,
        "evaluated>=30": (s.get("evaluated") or 0) >= 30,
        "win_rate>=0.5": (s.get("win_rate") is not None and s.get("win_rate") >= 0.5),
        "maxDD<=15": (md is None) or (md <= 15),
    }
    return {"met": all(checks.values()), "checks": checks, "days": days}

def cycle(scan_fn=None, portfolio=None, refresh_fn=None, evaluate_fn=None, digest_fn=None, limit=12):
    from brain4 import smart_scanner
    from execution import paper_runner
    from execution.paper_portfolio import PaperPortfolio, ACCOUNT_LOCK
    from learning import evaluate as ev, digest
    scan_fn = scan_fn or (lambda lim: smart_scanner.scan(limit=lim, pause=smart_scanner.SCAN_PAUSE))
    refresh_fn = refresh_fn or paper_runner.refresh
    out = {"opened": 0, "closed": 0, "errors": []}
    try:
        results = scan_fn(limit)
    except Exception as e:
        out["errors"].append("scan:%s" % e); results = []
    # счёт читаем только после долгого поиска, иначе затрём продажи сторожа
    with ACCOUNT_LOCK:
        portfolio = portfolio or PaperPortfolio()
        for d in (results or []):
            try:
                sc = {}
                for f in (d.agent_findings or []):
                    if f.get("agent") == "scanner":
                        sc = f.get("scores") or {}
                r = portfolio.open_position(d, sc.get("price_usd"), sc.get("liquidity_usd"), price_ts=time.time())
                if r.get("ok"):
                    out["opened"] += 1
            except Exception as e:
                out["errors"].append("open:%s" % e)
        try:
            prices, closed, eq = refresh_fn(portfolio)
            out["closed"] = len([c for c in (closed or []) if c.get("ok")])
            out["equity"] = eq
        except Exception as e:
            out["errors"].append("refresh:%s" % e)
    try:
        (evaluate_fn or (lambda: ev.main(["--horizon", "12", "--limit", "20"])))()
    except Exception as e:
        out["errors"].append("eval:%s" % e)
    try:
        rec = (digest_fn or digest.daily)()
        out["digest_date"] = rec.get("date")
    except Exception as e:
        out["errors"].append("digest:%s" % e)
    _log(out)
    return out

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not FF.V4_AUTONOMY:
        print("V4_AUTONOMY disabled. Export V4_AUTONOMY=true to run the autonomous PAPER training loop.")
        print("NOTE: this loop NEVER enables LIVE. Live requires Sprint 6B + explicit owner approval.")
        return 2
    interval = 300; cycles = 0; once = False
    i = 0
    while i < len(argv):
        if argv[i] == "--interval" and i + 1 < len(argv):
            interval = int(argv[i + 1]); i += 2; continue
        if argv[i] == "--cycles" and i + 1 < len(argv):
            cycles = int(argv[i + 1]); i += 2; continue
        if argv[i] == "--once":
            once = True; i += 1; continue
        i += 1
    if os.path.exists(STOP_FILE):
        os.remove(STOP_FILE)
    n = 0
    while True:
        if os.path.exists(STOP_FILE):
            _log({"event": "stopped"}); print("stop file present; exiting"); return 0
        c = cycle()
        n += 1
        print("cycle", n, "opened", c["opened"], "closed", c["closed"], "errors", len(c["errors"]))
        try:
            from learning import collector
            rows = collector.load_jsonl(os.path.join("monitoring", "daily_log.jsonl"))
            rep = None
            if os.path.exists("learning_report.json"):
                with open("learning_report.json", encoding="utf-8") as fh:
                    rep = json.load(fh)
            r = readiness(rows, rep)
            if r["met"]:
                with open(READINESS_FILE, "w", encoding="utf-8") as fh:
                    json.dump({"status": "READY_FOR_REVIEW", "generated_at": time.time(), "readiness": r}, fh, indent=2)
                print("READINESS MET ->", READINESS_FILE, "written. LIVE still requires manual Sprint 6B + owner approval.")
        except Exception as e:
            print("readiness err", e)
        if once:
            return 0
        if cycles and n >= cycles:
            return 0
        time.sleep(interval)

if __name__ == "__main__":
    sys.exit(main())
