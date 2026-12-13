"""Мозг Memecoin Desk: самообучение + прогноз P&L.
Не меняет правила стратегии (stop -6%, trail +12%, cap 8%, порог 70+).
Учится только на собственных сделках: winrate по корзинам score,
средний выигрыш/убыток, точность прогнозов, адаптивный размер (4%..8%)."""
import json, os, time, threading

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brain.json")
LOCK = threading.RLock()
PRIOR = {"win_prob": 0.45, "avg_win_pct": 18.0, "avg_loss_pct": 6.0, "n_equiv": 8}
BUCKETS = ["70-80", "80-90", "90-101"]

def _new():
    return {"lessons": 0,
            "buckets": {b: {"n": 0, "wins": 0, "pnl": 0.0} for b in BUCKETS},
            "avg_win_pct": PRIOR["avg_win_pct"], "avg_loss_pct": PRIOR["avg_loss_pct"],
            "fore": {"n": 0, "hit": 0, "ev_sum": 0.0, "real_sum": 0.0},
            "size_coef": 1.0, "updated": 0.0}

def load():
    with LOCK:
        try:
            with open(PATH) as f: return json.load(f)
        except Exception:
            try:
                import db as _db
                if _db.available():
                    _b = _db.brain_load()
                    if _b: return _b
            except Exception:
                pass
            return _new()

def _save(b):
    b["updated"] = time.time()
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f: json.dump(b, f)
    os.replace(tmp, PATH)
    try:
        import db as _db
        if _db.available(): _db.brain_save(b)
    except Exception:
        pass

def bucket_of(score):
    s = score or 70
    if s >= 90: return "90-101"
    if s >= 80: return "80-90"
    return "70-80"

def size_coef():
    return float(load().get("size_coef", 1.0))

def lessons():
    return int(load().get("lessons", 0))

def forecast(score, size_usd):
    """Ожидаемый профит/убыток сделки: EV = p*avg_win - (1-p)*avg_loss."""
    b = load()
    bk = b["buckets"].get(bucket_of(score), {"n": 0, "wins": 0})
    p = (bk["wins"] + PRIOR["win_prob"] * PRIOR["n_equiv"]) / (bk["n"] + PRIOR["n_equiv"])
    aw, al = b["avg_win_pct"], b["avg_loss_pct"]
    ev_pct = p * aw - (1 - p) * al
    return {"p": round(p, 3), "ev_pct": round(ev_pct, 2),
            "ev_usd": round(size_usd * ev_pct / 100.0, 2),
            "avg_win_pct": round(aw, 1), "avg_loss_pct": round(al, 1),
            "conf": round(min(1.0, bk["n"] / 12.0), 2),
            "bucket": bucket_of(score), "ts": time.time()}

def learn(entry, outcome):
    """entry: {score,size,fc}  outcome: {pnl,pct,trail}. Один урок = одна закрытая сделка."""
    with LOCK:
        b = load()
        score = (entry or {}).get("score") or 70
        pnl = float(outcome.get("pnl", 0.0)); pct = float(outcome.get("pct", 0.0))
        win = pnl > 0
        bk = b["buckets"][bucket_of(score)]
        bk["n"] += 1; bk["wins"] += 1 if win else 0; bk["pnl"] = round(bk["pnl"] + pnl, 2)
        a = 0.2
        if win:
            b["avg_win_pct"] = round(b["avg_win_pct"] * (1 - a) + max(pct, 0.1) * a, 2)
        else:
            b["avg_loss_pct"] = round(b["avg_loss_pct"] * (1 - a) + min(abs(pct), 12.0) * a, 2)
        fc = (entry or {}).get("fc") or {}
        if fc.get("ev_pct") is not None:
            b["fore"]["n"] += 1
            b["fore"]["ev_sum"] = round(b["fore"]["ev_sum"] + fc["ev_pct"], 2)
            b["fore"]["real_sum"] = round(b["fore"]["real_sum"] + pct, 2)
            if (fc["ev_pct"] >= 0) == win: b["fore"]["hit"] += 1
        c = b["size_coef"]
        c += (0.08 if (win and outcome.get("trail")) else 0.05) if win else -0.10
        b["size_coef"] = round(min(1.0, max(0.5, c)), 2)
        b["lessons"] += 1
        _save(b)
        return b
