
    db.trade_open(mint=mint, symbol=sym, pair=p.get("pairAddress"), entry=entry, qty=size / entry, size=size, stop=stop, score=score, fc=fc)
# --- db sync: log wrapper ---
if db.available():
    _log0 = log

    def log(*a, **k):
        _log0(*a, **k)
        try:
            rec = dict(k)
            rec["event"] = a[0] if a else k.get("event")
            db.event(rec)
        except Exception:
            pass
