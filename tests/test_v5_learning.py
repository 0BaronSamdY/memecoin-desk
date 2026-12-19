# Sprint 5A — self-learning COLLECT/EVALUATE tests (offline).
import json, os, tempfile, time, unittest
from learning import collector, outcomes as oc

class TestOutcomes(unittest.TestCase):
    def test_forward_return(self):
        self.assertAlmostEqual(oc.forward_return(1.0, 1.1), 10.0)
        self.assertIsNone(oc.forward_return(0, 1.0))
        self.assertIsNone(oc.forward_return(1.0, None))
    def test_label_buy(self):
        self.assertEqual(oc.label_decision("BUY_CANDIDATE", 8.0), "WIN")
        self.assertEqual(oc.label_decision("STRONG_BUY_CANDIDATE", -3.0), "FALSE_POSITIVE")
        self.assertEqual(oc.label_decision("BUY_CANDIDATE", 2.0), "NEUTRAL")
    def test_label_reject(self):
        self.assertEqual(oc.label_decision("REJECT", -2.0), "CORRECT_REJECT")
        self.assertEqual(oc.label_decision("REJECT", 9.0), "FALSE_NEGATIVE")
    def test_summarize(self):
        ev = [{"label": "WIN", "kind": "buy", "strategy_version": "v1"},
              {"label": "FALSE_POSITIVE", "kind": "buy", "strategy_version": "v1"},
              {"label": "CORRECT_REJECT", "kind": "reject", "strategy_version": "v1"},
              {"label": "FALSE_NEGATIVE", "kind": "reject", "strategy_version": "v1"},
              {"label": "UNKNOWN", "kind": "buy", "strategy_version": "v1"}]
        s = oc.summarize(ev)
        self.assertEqual(s["evaluated"], 4)
        self.assertEqual(s["wins"], 1)
        self.assertEqual(s["false_positives"], 1)
        self.assertEqual(s["false_negatives"], 1)
        self.assertAlmostEqual(s["win_rate"], 0.5)
        self.assertAlmostEqual(s["accuracy"], 0.5)

class TestCollector(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
    def tearDown(self):
        self.tmp.cleanup()
    def _w(self, name, rows):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + chr(10))
            fh.write("not-json-line" + chr(10))
        return p
    def test_load_jsonl_skips_bad(self):
        p = self._w("a.jsonl", [{"x": 1}])
        self.assertEqual(collector.load_jsonl(p), [{"x": 1}])
    def test_collect_paper_join(self):
        p = self._w("t.jsonl", [
            {"kind": "OPEN", "position_id": "p1", "symbol": "B", "decision": "BUY_CANDIDATE"},
            {"kind": "CLOSE", "position_id": "p1", "symbol": "B", "realized_pnl": 5.0, "return_pct": 5},
            {"kind": "CLOSE", "position_id": "p2", "symbol": "X", "realized_pnl": -2.0}])
        out = collector.collect_paper(collector.load_jsonl(p))
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["label"], "WIN")
        self.assertEqual(out[1]["label"], "FALSE_POSITIVE")
    def test_collect_shadow(self):
        now = time.time()
        dec = [{"decision_id": "d1", "token": "T", "symbol": "B", "timestamp": now - 99999,
                "decision": "BUY_CANDIDATE", "strategy_version": "v1",
                "agent_findings": [{"agent": "scanner", "scores": {"price_usd": 1.0}}]},
               {"decision_id": "d2", "token": "T2", "symbol": "R", "timestamp": now,
                "decision": "REJECT", "agent_findings": [{"agent": "scanner", "scores": {"price_usd": 1.0}}]}]
        prices = {"T": 1.2, "T2": 1.0}
        out = collector.collect_shadow(dec, lambda m: prices.get(m), horizon_sec=3600, now=now)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["label"], "WIN")
    def test_agent_reliability(self):
        dec = [{"agent_findings": [{"agent": "scanner", "status": "OK"}, {"agent": "whale", "status": "INSUFFICIENT_DATA"}]},
               {"agent_findings": [{"agent": "scanner", "status": "ERROR"}]}]
        r = collector.agent_reliability(dec)
        self.assertEqual(r["scanner"]["OK"], 1)
        self.assertEqual(r["scanner"]["ERROR"], 1)
        self.assertEqual(r["whale"]["INSUFFICIENT_DATA"], 1)

if __name__ == "__main__":
    unittest.main()
