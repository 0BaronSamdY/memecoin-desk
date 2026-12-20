# Sprint 6A — live gateway tests (offline, temp audit).
import os, tempfile, time, unittest
from execution.live_gateway import LiveGateway

def order(**kw):
    o = {"token": "T", "side": "buy", "notional": 50.0, "price": 1.0,
         "liquidity_usd": 1_000_000, "price_ts": time.time(), "gate": "PASS"}
    o.update(kw)
    return o

class TestLiveGateway(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gw = LiveGateway(audit_path=os.path.join(self.tmp.name, "audit.jsonl"))
    def tearDown(self):
        self.tmp.cleanup()
    def test_execute_always_disabled(self):
        r = self.gw.execute(order(), confirmation_token="yes")
        self.assertEqual(r["status"], "REJECTED")
        self.assertEqual(r["reason"], "live_disabled")
    def test_preview_ok_no_execute(self):
        p = self.gw.preview(order())
        self.assertEqual(p["status"], "PREVIEW_OK")
        self.assertFalse(p["will_execute"])
        self.assertTrue(p["requires_manual_confirmation"])
    def test_preview_gate_block(self):
        p = self.gw.preview(order(gate="BLOCK"))
        self.assertEqual(p["status"], "REJECTED")
        self.assertIn("gate_not_pass", p["reasons"])
    def test_preview_stale(self):
        p = self.gw.preview(order(price_ts=time.time() - 9999))
        self.assertIn("stale_price", p["reasons"])
    def test_preview_notional_limit(self):
        p = self.gw.preview(order(notional=99999))
        self.assertIn("notional_limit", p["reasons"])
    def test_private_key_refused(self):
        r = self.gw.attach_private_key("secret")
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "private_keys_never_accepted")
    def test_wallet_validation(self):
        self.assertFalse(self.gw.connect_wallet("short")["ok"])
        self.assertTrue(self.gw.connect_wallet("A" * 44)["ok"])
    def test_emergency_stop(self):
        self.gw.emergency_stop()
        p = self.gw.preview(order())
        self.assertIn("emergency_stopped", p["reasons"])
    def test_duplicate_idempotency(self):
        o = order(idempotency_key="k1")
        self.gw.execute(o)
        r2 = self.gw.execute(o)
        self.assertEqual(r2["reason"], "duplicate_order")
    def test_audit_written(self):
        self.gw.preview(order())
        self.assertTrue(os.path.exists(self.gw.audit_path))
        with open(self.gw.audit_path, encoding="utf-8") as fh:
            self.assertGreater(len(fh.read().strip().splitlines()), 0)

if __name__ == "__main__":
    unittest.main()
