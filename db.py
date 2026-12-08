"""Внешняя память (Supabase Postgres). Без DATABASE_URL молча отключена."""
import os, time, json, threading
from urllib.parse import urlparse, unquote
try:
    import psycopg2
    DRIVER = 'psycopg2'
except Exception:
    try:
        import pg8000.dbapi
        DRIVER = 'pg8000'
    except Exception:
        DRIVER = None
URL = os.environ.get('DATABASE_URL', '')
LOCK = threading.Lock()
_conn = None
_dead = False
_fails = 0

def available():
    return bool(DRIVER and URL and not _dead)

def _jv(v):
    if isinstance(v, str):
        try: return json.loads(v)
        except Exception: return {}
    return v if v is not None else {}

def _connect():
    if DRIVER == 'psycopg2':
        c = psycopg2.connect(URL, connect_timeout=8)
        c.autocommit = True
        return c
    u = urlparse(URL)
    c = pg8000.dbapi.connect(user=unquote(u.username or 'postgres'),
                             password=unquote(u.password or ''),
                             host=u.hostname, port=u.port or 5432,
                             database=(u.path or '/postgres').lstrip('/'),
                             timeout=8)
    c.autocommit = True
    return c

def sql(q, args=None, fetch=False):
    global _dead, _fails, _conn
    if not available():
        return None
    with LOCK:
        try:
            if _conn is None or getattr(_conn, 'closed', False):
                _conn = _connect()
            c = _conn.cursor()
            c.execute(q, args or ())
            out = c.fetchall() if fetch else None
            c.close()
            _fails = 0
            return out
        except Exception:
            _fails += 1
            try:
                if _conn: _conn.close()
            except Exception: pass
            _conn = None
            if _fails >= 5: _dead = True
            return None

def event(rec):
    r = dict(rec or {}); ts = r.get('ts') or time.time(); r['ts'] = ts
    sql("insert into md_events(ts,event,payload) values(%s,%s,%s::jsonb)",
        (ts, r.get('event'), json.dumps(r, default=str)))

def trade_open(mint, symbol, pair, entry, qty, size, stop, score, fc=None):
    sql("insert into md_trades(mint,symbol,pair,status,opened,entry,qty,size,stop,score,fc) "
        "values(%s,%s,%s,'open',%s,%s,%s,%s,%s,%s,%s::jsonb)",
        (mint, symbol, pair, time.time(), entry, qty, size, stop, score, json.dumps(fc or {}, default=str)))

def trade_close(mint, symbol, pnl, pct, trail):
    sql("update md_trades set status='closed', closed=%s, pnl=%s, pct=%s, trail=%s "
        "where mint=%s and status='open'", (time.time(), pnl, pct, bool(trail), mint))

def load_state():
    cl = sql("select symbol,pnl,pct,trail,fc,size,closed from md_trades where status='closed' order by id", fetch=True) or []
    op = sql("select mint,symbol,pair,entry,qty,size,stop,score,fc,opened from md_trades where status='open'", fetch=True) or []
    if not cl and not op: return None
    closed = [dict(symbol=r[0], pnl=r[1], pct=r[2], trail=r[3], fc=_jv(r[4]), size=r[5], ts=r[6]) for r in cl]
    pos = {}; cash = 1000.0
    for r in op:
        pos[r[0]] = dict(symbol=r[1], pair=r[2], entry=r[3], qty=r[4], size=r[5], stop=r[6],
                         peak=r[3], last=r[3], trail=False, opened=r[9], score=r[7], fc=_jv(r[8]))
        cash -= r[5]
    for r in cl: cash += (r[5] or 0) + (r[1] or 0)
    return dict(cash=round(cash, 2), closed=closed, pos=pos)

def events_tail(n=200):
    rows = sql("select payload from md_events order by id desc limit %s", (n,), fetch=True) or []
    return [_jv(r[0]) for r in reversed(rows)]

def brain_save(b):
    sql("insert into md_kv(key,value,updated) values('brain',%s::jsonb,%s) "
        "on conflict(key) do update set value=excluded.value, updated=excluded.updated",
        (json.dumps(b, default=str), time.time()))

def brain_load():
    r = sql("select value from md_kv where key='brain'", fetch=True)
    return _jv(r[0][0]) if r else None
