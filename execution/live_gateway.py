# Live Gateway (Sprint 6A) — architecture only. HARD-DISABLED execution.
# No private keys accepted; no signing; no network sends. Fail-closed.
import json, os, time
from execution.paper_executor import estimate_impact_pct

AUDIT_PATH = os.environ.get("V4_LIVE_AUDIT", "live_audit.jsonl")
MAX_NOTIONAL_USD = 100.0
MAX_PRICE_AGE_SEC = 60
SLIPPAGE_BPS = 50
FEE_BPS = 25

class LiveGateway:
    def __init__(self, audit_path=AUDIT_PATH, max_notional=MAX_NOTIONAL_USD, max_age=MAX_PRICE_AGE_SEC):
        self.audit_path = audit_path
        self.max_notional = max_notional
        self.max_age = max_age
        self._stopped = False
        self._wallet = None
        self._seen = set()
    def _audit(self, action, payload):
        rec = {"ts": time.time(), "action": action}
        rec.update(payload)
        with open(self.audit_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + chr(10))
    def status(self):
        return {"enabled": False, "mode": "LIVE_DISABLED", "wallet_connected": bool(self._wallet),
                "wallet": self._wallet, "emergency_stopped": self._stopped,
                "max_notional_usd": self.max_notional}
    def connect_wallet(self, pubkey):
        if not isinstance(pubkey, str) or not (32 <= len(pubkey) <= 44):
            return {"ok": False, "reason": "invalid_pubkey"}
        self._wallet = pubkey
        self._audit("connect_wallet", {"wallet": pubkey})
        return {"ok": True, "wallet": pubkey}
    def attach_private_key(self, *a, **k):
        self._audit("private_key_refused", {})
        return {"ok": False, "reason": "private_keys_never_accepted"}
    def emergency_stop(self):
        self._stopped = True
        self._audit("emergency_stop", {})
        return {"ok": True, "stopped": True}
    def reset_stop(self):
        self._stopped = False
        self._audit("reset_stop", {})
        return {"ok": True, "stopped": False}
    def preview(self, order):
        tok = order.get("token"); side = order.get("side", "buy")
        notional = float(order.get("notional") or 0)
        price = order.get("price"); liq = order.get("liquidity_usd")
        pts = order.get("price_ts"); gate = order.get("gate")
        now = time.time()
        reasons = []
        if self._stopped: reasons.append("emergency_stopped")
        if gate != "PASS": reasons.append("gate_not_pass")
        if price is None or price <= 0: reasons.append("no_price")
        if pts is not None and (now - pts) > self.max_age: reasons.append("stale_price")
        if notional <= 0 or notional > self.max_notional: reasons.append("notional_limit")
        if side not in ("buy", "sell"): reasons.append("invalid_side")
        impact = estimate_impact_pct(liq, notional)
        slip = SLIPPAGE_BPS / 10000.0
        if price and side == "buy":
            expected = price * (1 + slip + (impact or 0) / 100.0)
        elif price:
            expected = price * (1 - slip)
        else:
            expected = None
        prev = {"token": tok, "side": side, "notional": notional, "market_price": price,
                "expected_price": expected, "impact_pct": impact, "slippage_bps": SLIPPAGE_BPS,
                "fee_bps": FEE_BPS, "est_fees": notional * FEE_BPS / 10000.0, "wallet": self._wallet,
                "requires_manual_confirmation": True, "will_execute": False}
        if reasons:
            prev["status"] = "REJECTED"; prev["reasons"] = reasons
            self._audit("preview_rejected", {"token": tok, "reasons": reasons})
        else:
            prev["status"] = "PREVIEW_OK"
            self._audit("preview_ok", {"token": tok, "notional": notional})
        return prev
    def execute(self, order, confirmation_token=None):
        key = order.get("idempotency_key")
        if key and key in self._seen:
            self._audit("execute_duplicate", {"key": key})
            return {"status": "REJECTED", "reason": "duplicate_order"}
        if key:
            self._seen.add(key)
        self._audit("execute_attempt", {"token": order.get("token"), "confirmed": bool(confirmation_token)})
        return {"status": "REJECTED", "reason": "live_disabled",
                "detail": "LIVE execution hard-disabled until Sprint 6B + explicit approval + 30d paper."}
