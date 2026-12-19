#!/usr/bin/env python3
# Sprint 1 Phase B3 — additive SQL migration + isolated Postgres persistence (default OFF).
import os, sys, subprocess

FILES = {}
FILES["brain4/v4_db.py"] = '''# v4 Postgres persistence — isolated from legacy db.py (never touches its fail-counter).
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
'''
FILES["db/migrations/001_v4_foundation.sql"] = '''-- Memecoin Desk v4.0 — Sprint 1 foundation migration (ADDITIVE ONLY).
-- Creates only new v4_* tables. Never modifies existing v3.3 tables. Safe to re-run.
CREATE TABLE IF NOT EXISTS v4_strategy_versions (
    id serial PRIMARY KEY,
    version text NOT NULL UNIQUE,
    weights jsonb NOT NULL,
    thresholds jsonb,
    is_active boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS v4_decisions (
    decision_id text PRIMARY KEY,
    ts double precision NOT NULL,
    token_address text NOT NULL,
    symbol text,
    decision text NOT NULL,
    opportunity_score double precision,
    risk_score double precision,
    confidence double precision,
    risk_gate text,
    trading_mode text,
    strategy_version text,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_v4_decisions_token ON v4_decisions(token_address);
CREATE INDEX IF NOT EXISTS idx_v4_decisions_ts ON v4_decisions(ts DESC);
CREATE TABLE IF NOT EXISTS v4_agent_runs (
    id bigserial PRIMARY KEY,
    decision_id text NOT NULL REFERENCES v4_decisions(decision_id) ON DELETE CASCADE,
    agent text NOT NULL,
    status text NOT NULL,
    payload jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_v4_agent_runs_decision ON v4_agent_runs(decision_id);
'''
FILES["scripts/apply_v4_migration.py"] = '''#!/usr/bin/env python3
# Apply Sprint 1 v4 migration. Requires DATABASE_URL. Refuses otherwise. Additive only.
import os, sys
from urllib.parse import urlparse

def main():
    if not os.environ.get("DATABASE_URL"):
        sys.exit("ERROR: DATABASE_URL not set. Refusing to run migration without a target DB.")
    here = os.path.dirname(os.path.abspath(__file__))
    sql_path = os.path.join(here, "..", "db", "migrations", "001_v4_foundation.sql")
    sql = open(sql_path, encoding="utf-8").read()
    url = os.environ["DATABASE_URL"]
    try:
        import psycopg2
        conn = psycopg2.connect(url)
    except Exception:
        import pg8000
        p = urlparse(url)
        conn = pg8000.dbapi.connect(user=p.username or "postgres", password=p.password or "",
                                    host=p.hostname or "localhost", port=p.port or 5432,
                                    database=(p.path or "/postgres").lstrip("/"))
    cur = conn.cursor()
    applied = 0
    for chunk in sql.split(";"):
        body = chunk.strip()
        if not body or all(l.strip().startswith("--") or not l.strip() for l in body.splitlines()):
            continue
        cur.execute(body)
        applied += 1
    conn.commit()
    cur.close(); conn.close()
    print("Migration 001_v4_foundation applied (%d statements)." % applied)

if __name__ == "__main__":
    main()
'''
FILES["tests/test_v4_db.py"] = '''# Phase B3 — migration + isolated persistence tests (offline, no DB required).
import os, tempfile, time, unittest
from core import feature_flags as FF
from brain4 import v4_db
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQL = os.path.join(ROOT, "db", "migrations", "001_v4_foundation.sql")

class TestV4Db(unittest.TestCase):
    def test_no_db_available(self):
        self.assertFalse(v4_db.available())
    def test_save_returns_false_without_db(self):
        self.assertFalse(v4_db.save_decision({"decision_id": "x", "timestamp": 0,
                                              "token_address": "t", "decision": "WATCH"}))
    def test_migration_additive_only(self):
        s = open(SQL, encoding="utf-8").read().upper()
        self.assertIn("IF NOT EXISTS", s)
        self.assertNotIn("ALTER TABLE", s)
        self.assertNotIn("DROP TABLE", s)
    def test_persist_flag_default_off(self):
        self.assertFalse(FF.V4_DB_PERSIST)
    def test_engine_ok_with_persist_on_no_db(self):
        from brain4.models import AgentFinding, SourceMeta
        from brain4.agent_registry import AgentRegistry
        from brain4.decision_engine import DecisionEngine
        from agents.base import BaseAgent
        class A(BaseAgent):
            def __init__(s, n, f):
                s.name = n; s.f = f
            def analyze(s, t, c):
                return s.f
        f = AgentFinding(agent="scanner", scores={"momentum": 80, "volume_24h_usd": 40000,
            "liquidity_usd": 80000, "market_trend": 70, "market_condition": "UPTREND", "symbol": "T"},
            sources=[SourceMeta("dexscreener", time.time())])
        old = FF.V4_DB_PERSIST
        FF.V4_DB_PERSIST = True
        try:
            reg = AgentRegistry(); reg.register(A("scanner", f))
            with tempfile.TemporaryDirectory() as td:
                d = DecisionEngine(reg, log_path=os.path.join(td, "d.jsonl")).analyze("M")
            self.assertIn(d.decision, ("INSUFFICIENT_DATA", "WATCH", "BUY_CANDIDATE",
                                       "STRONG_BUY_CANDIDATE", "REJECT"))
        finally:
            FF.V4_DB_PERSIST = old

if __name__ == "__main__":
    unittest.main()
'''

B3_DOC = '''

## Phase B3 — additive SQL migration + isolated Postgres persistence (default OFF)
- db/migrations/001_v4_foundation.sql — ADDITIVE only (IF NOT EXISTS; v4_strategy_versions, v4_decisions, v4_agent_runs). No ALTER/DROP.
- brain4/v4_db.py — isolated Postgres writer; NEVER touches legacy db.py fail-counter; no-op unless DATABASE_URL + table + V4_DB_PERSIST.
- scripts/apply_v4_migration.py — refuses without DATABASE_URL; splits statements for psycopg2/pg8000.
- decision_engine._log — writes Postgres only when FF.V4_DB_PERSIST (default false); JSONL always.
- Rollback: drop v4_* tables (or leave; they are unused while flag off); remove v4_db.py / migration / script.
'''

def main():
    if not os.path.isfile("app.py") or not os.path.isfile("memecoin_desk.py"):
        sys.exit("ERROR: run from repo root (memecoin-desk)")
    target = "feature/trading-brain-v4-foundation"
    br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    if br != target:
        r = subprocess.run(["git", "checkout", "-b", target], capture_output=True, text=True)
        if r.returncode != 0:
            r = subprocess.run(["git", "checkout", target], capture_output=True, text=True)
            if r.returncode != 0:
                sys.exit("ERROR branch: " + r.stderr)
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        created += 1; print("created:", path)
    # feature flag (default OFF)
    fp = "core/feature_flags.py"
    s = open(fp, encoding="utf-8").read()
    if "V4_DB_PERSIST" not in s:
        with open(fp, "a", encoding="utf-8") as fh:
            fh.write('\nV4_DB_PERSIST = _env_bool("V4_DB_PERSIST", False)\n')
        print("updated:", fp)
    # decision_engine._log -> optional Postgres write (isolated, guarded)
    dp = "brain4/decision_engine.py"
    s = open(dp, encoding="utf-8").read()
    i = s.find("    def _log(self, d):")
    if i != -1 and "V4_DB_PERSIST" not in s:
        new_log = '''    def _log(self, d):
        try:
            with open(self.log_path,"a",encoding="utf-8") as fh:
                fh.write(json.dumps(d.to_dict(),ensure_ascii=False,default=str)+chr(10))
        except Exception:
            pass
        if FF.V4_DB_PERSIST:
            try:
                from brain4 import v4_db
                v4_db.save_decision(d)
            except Exception:
                pass
'''
        with open(dp, "w", encoding="utf-8") as fh:
            fh.write(s[:i] + new_log)
        print("patched:", dp, "(optional Postgres persistence)")
    dp2 = "docs/SPRINT1.md"
    if os.path.exists(dp2):
        d = open(dp2, encoding="utf-8").read()
        if "## Phase B3" not in d:
            with open(dp2, "a", encoding="utf-8") as fh:
                fh.write(B3_DOC)
            print("updated:", dp2)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
