# v4 Postgres persistence — isolated from legacy db.py (never touches its fail-counter).
# Active only when DATABASE_URL set AND migration applied AND V4_DB_PERSIST=true.
import json, os, threading
from urllib.parse import urlparse

_lock = threading.Lock()
_state = {"checked": False, "ok": False}

def _driver():
    try:
        import psycopg2
        return "psycopg2"
    except Exception:
        pass
    try:
        import pg8000
        return "pg8000"
    except Exception:
        return None

def available():
    return bool(os.environ.get("DATABASE_URL")) and _driver() is not None

def _connect():
    url = os.environ.get("DATABASE_URL", "")
    if _driver() == "psycopg2":
        import psycopg2
        return psycopg2.connect(url)
    import pg8000
    p = urlparse(url)
    return pg8000.dbapi.connect(
        user=p.username or "postgres",
        password=p.password or "",
        host=p.hostname or "localhost",
        port=p.port or 5432,
        database=(p.path or "/postgres").lstrip("/"),
    )

def table_exists(name="v4_decisions"):
    with _lock:
        if _state["checked"]:
            return _state["ok"]
        ok = False
        try:
            conn = _connect()
            cur = conn.cursor()
            cur.execute("select to_regclass(%s)", (name,))
            row = cur.fetchone()
            ok = bool(row and row[0])
            cur.close(); conn.close()
        except Exception:
            ok = False
        _state["checked"] = True
        _state["ok"] = ok
        return ok

def reset_cache():
    with _lock:
        _state["checked"] = False
        _state["ok"] = False

def save_decision(d):
    if not available():
        return False
    if not table_exists():
        return False
    rec = d.to_dict() if hasattr(d, "to_dict") else dict(d)
    try:
        conn = _connect()
        cur = conn.cursor()
        cur.execute(
            "insert into v4_decisions(decision_id, ts, token_address, symbol, decision, "
            "opportunity_score, risk_score, confidence, risk_gate, trading_mode, strategy_version, payload) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb) "
            "on conflict (decision_id) do nothing",
            (rec["decision_id"], rec["timestamp"], rec["token_address"], rec.get("symbol", ""),
             rec["decision"], rec.get("opportunity_score"), rec.get("risk_score"), rec.get("confidence"),
             rec.get("risk_gate"), rec.get("trading_mode"), rec.get("strategy_version"),
             json.dumps(rec, ensure_ascii=False, default=str)))
        conn.commit()
        cur.close(); conn.close()
        return True
    except Exception:
        return False
