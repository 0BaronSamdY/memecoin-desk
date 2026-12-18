# Phase B3 — migration + isolated persistence tests (offline, no DB required).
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
