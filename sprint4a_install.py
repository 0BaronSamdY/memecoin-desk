#!/usr/bin/env python3
# Sprint 4A — isolated Paper Execution Engine 2.0. Legacy bot/DB untouched.
import os, sys, subprocess

FILES = {}
FILES["execution/__init__.py"] = "# v4 execution package (isolated paper simulator)\n"
FILES["execution/paper_executor.py"] = '''# Paper Execution Engine 2.0 (Sprint 4A) — realistic isolated simulation.
# Never touches legacy memecoin_desk.py / paper_state.json / DB. PAPER mode only.
import time, uuid
from brain4.scoring_engine import clamp

FEE_BPS_DEFAULT = 25
SLIPPAGE_BPS_DEFAULT = 50
MAX_POOL_FRACTION = 0.02
MAX_PRICE_AGE_SEC = 120

def estimate_impact_pct(liquidity_usd, notional):
    if not liquidity_usd or liquidity_usd <= 0 or notional <= 0:
        return None
    reserve = liquidity_usd / 2.0
    return clamp(100.0 * notional / (reserve + notional), 0.0, 100.0)

def simulate_entry(market_price, liquidity_usd, notional, ts=None, price_ts=None,
                   fee_bps=FEE_BPS_DEFAULT, slippage_bps=SLIPPAGE_BPS_DEFAULT,
                   max_pool_fraction=MAX_POOL_FRACTION, max_age=MAX_PRICE_AGE_SEC):
    now = ts if ts is not None else time.time()
    if market_price is None or market_price <= 0:
        return {"status": "REJECTED", "reason": "no_market_price",
                "filled_notional": 0.0, "unfilled_notional": notional}
    if price_ts is not None and (now - price_ts) > max_age:
        return {"status": "REJECTED", "reason": "stale_price",
                "filled_notional": 0.0, "unfilled_notional": notional}
    cap = (liquidity_usd or 0.0) * max_pool_fraction
    filled = min(notional, cap) if cap > 0 else notional
    unfilled = max(0.0, notional - filled)
    impact = estimate_impact_pct(liquidity_usd, filled) or 0.0
    slip = slippage_bps / 10000.0
    fee = fee_bps / 10000.0
    exec_price = market_price * (1.0 + impact / 100.0 + slip)
    qty = filled / exec_price if exec_price > 0 else 0.0
    fees_paid = filled * fee
    status = "FILLED" if unfilled <= 1e-9 else "PARTIAL"
    return {"status": status, "order_id": uuid.uuid4().hex, "market_price": market_price,
            "expected_price": market_price * (1.0 + slip), "exec_price": exec_price,
            "impact_pct": impact, "slippage_bps": slippage_bps, "fee_bps": fee_bps,
            "notional": notional, "filled_notional": filled, "unfilled_notional": unfilled,
            "qty": qty, "fees_paid": fees_paid, "ts": now}

def simulate_exit(entry, exit_price, fee_bps=FEE_BPS_DEFAULT, slippage_bps=SLIPPAGE_BPS_DEFAULT):
    if not entry or entry.get("status") not in ("FILLED", "PARTIAL") or not entry.get("qty"):
        return {"status": "REJECTED", "reason": "no_open_position"}
    if exit_price is None or exit_price <= 0:
        return {"status": "REJECTED", "reason": "no_exit_price"}
    qty = entry["qty"]
    slip = slippage_bps / 10000.0
    fee = fee_bps / 10000.0
    exec_price = exit_price * (1.0 - slip)
    gross = qty * exec_price
    fees = gross * fee
    net = gross - fees
    cost = entry["filled_notional"] + entry.get("fees_paid", 0.0)
    pnl = net - cost
    return {"status": "CLOSED", "exec_price": exec_price, "gross": gross, "fees_paid": fees,
            "net_proceeds": net, "cost_basis": cost, "realized_pnl": pnl,
            "return_pct": (pnl / cost * 100.0) if cost else 0.0}

def max_drawdown(equity):
    if not equity:
        return 0.0
    peak = equity[0]; mdd = 0.0
    for v in equity:
        peak = max(peak, v)
        if peak > 0:
            mdd = max(mdd, (peak - v) / peak * 100.0)
    return mdd
'''
FILES["tests/test_v4_paper.py"] = '''# Sprint 4A — paper execution engine tests (offline).
import time, unittest
from execution.paper_executor import simulate_entry, simulate_exit, max_drawdown, estimate_impact_pct

class TestPaperExecutor(unittest.TestCase):
    def test_entry_filled_with_costs(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        self.assertEqual(e["status"], "FILLED")
        self.assertGreater(e["exec_price"], 1.0)
        self.assertGreater(e["fees_paid"], 0)
        self.assertGreater(e["qty"], 0)
        self.assertEqual(e["unfilled_notional"], 0.0)
    def test_partial_fill_cap(self):
        e = simulate_entry(1.0, 10_000, 5_000.0)
        self.assertEqual(e["status"], "PARTIAL")
        self.assertAlmostEqual(e["filled_notional"], 200.0)
        self.assertAlmostEqual(e["unfilled_notional"], 4_800.0)
    def test_stale_rejected(self):
        e = simulate_entry(1.0, 1_000_000, 100.0, price_ts=time.time() - 9999)
        self.assertEqual(e["status"], "REJECTED")
        self.assertEqual(e["reason"], "stale_price")
    def test_no_price_rejected(self):
        e = simulate_entry(None, 1_000_000, 100.0)
        self.assertEqual(e["status"], "REJECTED")
    def test_exit_pnl_positive_on_raise(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        x = simulate_exit(e, 1.2)
        self.assertEqual(x["status"], "CLOSED")
        self.assertGreater(x["realized_pnl"], 0)
    def test_exit_pnl_negative_on_drop(self):
        e = simulate_entry(1.0, 1_000_000, 100.0)
        x = simulate_exit(e, 0.8)
        self.assertLess(x["realized_pnl"], 0)
    def test_exit_without_entry_rejected(self):
        self.assertEqual(simulate_exit(None, 1.2)["status"], "REJECTED")
    def test_max_drawdown(self):
        self.assertAlmostEqual(max_drawdown([100, 120, 90, 110]), 25.0)
    def test_impact_none_on_bad_input(self):
        self.assertIsNone(estimate_impact_pct(0, 100))
        self.assertIsNone(estimate_impact_pct(1000, 0))

if __name__ == "__main__":
    unittest.main()
'''

def patch(path, old, new):
    if not os.path.exists(path):
        print("WARN missing:", path); return
    s = open(path, encoding="utf-8").read()
    if new in s:
        print("already patched:", path); return
    if old not in s:
        print("WARN target not found:", path); return
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    print("patched:", path)

CLI_HELPER = '''

def print_paper_sim(d):
    sc = {}
    for f in (d.agent_findings or []):
        if f.get("agent") == "scanner":
            sc = f.get("scores") or {}
    price = sc.get("price_usd"); liq = sc.get("liquidity_usd")
    print("--- PAPER SIM (not a real trade, not persisted) ---")
    if d.decision not in ("BUY_CANDIDATE", "STRONG_BUY_CANDIDATE") or d.risk_gate != "PASS":
        print("no simulated entry: decision=%s gate=%s" % (d.decision, d.risk_gate))
        return
    e = simulate_entry(price, liq, 50.0)
    print("entry: %s notional=$50 filled=$%s unfilled=$%s exec=%s impact=%s%% fees=$%s" % (
        e["status"], e.get("filled_notional"), e.get("unfilled_notional"),
        e.get("exec_price"), e.get("impact_pct"), e.get("fees_paid")))
    if e["status"] in ("FILLED", "PARTIAL") and price:
        x = simulate_exit(e, price * 1.1)
        print("exit @+10%%: %s pnl=$%s (%s%%)" % (
            x["status"], round(x.get("realized_pnl", 0.0), 4), round(x.get("return_pct", 0.0), 2)))
'''

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        open(path, "w", encoding="utf-8").write(content)
        created += 1; print("created:", path)
    patch("brain4/cli.py", "from brain4 import runtime\n",
          "from brain4 import runtime\nfrom execution.paper_executor import simulate_entry, simulate_exit\n")
    cp = "brain4/cli.py"
    s = open(cp, encoding="utf-8").read()
    if "def print_paper_sim" not in s:
        s = s.replace("def main(argv=None):", CLI_HELPER.strip() + "\n\n\ndef main(argv=None):", 1)
        open(cp, "w", encoding="utf-8").write(s)
        print("patched:", cp, "(helper)")
    patch("brain4/cli.py",
          '        print("Full log: v4_decision_log.jsonl (decision_id=%s)" % d.decision_id)\n    return 0\n',
          '        print("Full log: v4_decision_log.jsonl (decision_id=%s)" % d.decision_id)\n    if "--paper-sim" in argv:\n        print_paper_sim(d)\n    return 0\n')
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Sprint 4" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 4A — Paper Execution Engine 2.0 (isolated)\n'
                         '- execution/paper_executor.py — fees/slippage/AMM-impact/partial fills; fail-closed on stale/missing price.\n'
                         '- Never touches legacy memecoin_desk.py / paper_state.json / DB.\n'
                         '- CLI flag --paper-sim prints a clearly-labelled SIM (not a real trade, not persisted).\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
