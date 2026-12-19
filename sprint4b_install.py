#!/usr/bin/env python3
# Sprint 4B — isolated PAPER execution circuit (portfolio + runner). Legacy untouched.
import os, sys, subprocess

FILES = {}
FILES["execution/paper_portfolio.py"] = '''# Paper Portfolio 2.0 — isolated virtual portfolio (PAPER mode), own balance/state.
import json, os, time, uuid
from execution.paper_executor import simulate_entry, simulate_exit

DEFAULT_BALANCE = 1000.0
MAX_OPEN_POSITIONS = 5
MAX_EXPOSURE_FRACTION = 0.5
PER_TRADE_FRACTION = 0.1
DAILY_LOSS_LIMIT_PCT = 10.0
TAKE_PROFIT_PCT = 20.0
STOP_LOSS_PCT = 10.0
MAX_PRICE_AGE_SEC = 120
STATE_DEFAULT = "paper2_state.json"
TRADES_DEFAULT = "paper2_trades.jsonl"

class PaperPortfolio:
    def __init__(self, balance=DEFAULT_BALANCE, state_path=STATE_DEFAULT, trades_path=TRADES_DEFAULT,
                 max_positions=MAX_OPEN_POSITIONS, max_exposure_frac=MAX_EXPOSURE_FRACTION,
                 per_trade_frac=PER_TRADE_FRACTION, daily_loss_pct=DAILY_LOSS_LIMIT_PCT,
                 tp_pct=TAKE_PROFIT_PCT, sl_pct=STOP_LOSS_PCT, max_age=MAX_PRICE_AGE_SEC):
        self.state_path = state_path; self.trades_path = trades_path
        self.max_positions = max_positions; self.max_exposure_frac = max_exposure_frac
        self.per_trade_frac = per_trade_frac; self.daily_loss_pct = daily_loss_pct
        self.tp_pct = tp_pct; self.sl_pct = sl_pct; self.max_age = max_age
        self.state = self._load(balance)
    def _load(self, balance):
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, encoding="utf-8") as fh:
                    return json.load(fh)
            except Exception:
                pass
        return {"balance_initial": balance, "cash": balance, "positions": {},
                "realized_pnl": 0.0, "day": time.strftime("%Y-%m-%d"), "day_realized": 0.0, "equity": []}
    def save(self):
        with open(self.state_path, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, ensure_ascii=False)
    def _trade(self, kind, payload):
        rec = dict(payload); rec["kind"] = kind; rec["ts"] = time.time(); rec["mode"] = "PAPER"
        with open(self.trades_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False, default=str) + chr(10))
    def _roll_day(self):
        today = time.strftime("%Y-%m-%d")
        if self.state["day"] != today:
            self.state["day"] = today; self.state["day_realized"] = 0.0
    def equity_value(self, prices=None):
        eq = self.state["cash"]
        for pos in self.state["positions"].values():
            p = (prices or {}).get(pos["token"]) or pos.get("last_price") or pos["entry_exec"]
            eq += pos["qty"] * p
        return eq
    def open_exposure(self):
        return sum(p["filled_notional"] for p in self.state["positions"].values())
    def open_position(self, decision, price, liquidity_usd, price_ts=None, ts=None):
        now = ts if ts is not None else time.time()
        gate = getattr(decision, "risk_gate", None)
        dec = getattr(decision, "decision", None)
        if gate != "PASS":
            return {"ok": False, "reason": "gate_not_pass"}
        if dec not in ("BUY_CANDIDATE", "STRONG_BUY_CANDIDATE"):
            return {"ok": False, "reason": "not_buy_decision"}
        if price is None or price <= 0:
            return {"ok": False, "reason": "no_market_price"}
        if price_ts is not None and (now - price_ts) > self.max_age:
            return {"ok": False, "reason": "stale_price"}
        if len(self.state["positions"]) >= self.max_positions:
            return {"ok": False, "reason": "max_positions"}
        self._roll_day()
        eq = self.equity_value()
        notional = eq * self.per_trade_frac
        if self.open_exposure() + notional > eq * self.max_exposure_frac:
            return {"ok": False, "reason": "exposure_limit"}
        if self.state["day_realized"] <= -eq * self.daily_loss_pct / 100.0:
            return {"ok": False, "reason": "daily_loss_limit"}
        e = simulate_entry(price, liquidity_usd, notional, ts=now, price_ts=price_ts)
        if e["status"] == "REJECTED":
            return {"ok": False, "reason": e.get("reason", "entry_rejected")}
        pid = uuid.uuid4().hex
        pos = {"id": pid, "token": getattr(decision, "token_address", ""), "symbol": getattr(decision, "symbol", ""),
               "qty": e["qty"], "entry_exec": e["exec_price"], "filled_notional": e["filled_notional"],
               "unfilled_notional": e["unfilled_notional"], "fees_paid": e["fees_paid"], "ts": now,
               "last_price": price, "tp": e["exec_price"] * (1 + self.tp_pct / 100.0),
               "sl": e["exec_price"] * (1 - self.sl_pct / 100.0), "status": e["status"]}
        self.state["cash"] -= (e["filled_notional"] + e["fees_paid"])
        self.state["positions"][pid] = pos
        self._trade("OPEN", {"position_id": pid, "symbol": pos["symbol"], "qty": pos["qty"],
                             "exec_price": pos["entry_exec"], "notional": pos["filled_notional"],
                             "fees": pos["fees_paid"], "decision": dec})
        self.save()
        return {"ok": True, "position": pos, "entry": e}
    def mark(self, prices, ts=None):
        for pos in self.state["positions"].values():
            p = (prices or {}).get(pos["token"])
            if p:
                pos["last_price"] = p
        self.save()
    def close_position(self, pid, price, reason, ts=None):
        pos = self.state["positions"].get(pid)
        if not pos:
            return {"ok": False, "reason": "no_position"}
        entry = {"status": pos["status"], "qty": pos["qty"], "filled_notional": pos["filled_notional"],
                 "fees_paid": pos["fees_paid"]}
        x = simulate_exit(entry, price)
        if x["status"] != "CLOSED":
            return {"ok": False, "reason": x.get("reason", "exit_rejected")}
        self.state["cash"] += x["net_proceeds"]
        self.state["realized_pnl"] += x["realized_pnl"]
        self._roll_day()
        self.state["day_realized"] += x["realized_pnl"]
        del self.state["positions"][pid]
        self._trade("CLOSE", {"position_id": pid, "symbol": pos["symbol"], "reason": reason,
                              "exec_price": x["exec_price"], "realized_pnl": x["realized_pnl"],
                              "return_pct": x["return_pct"]})
        self.save()
        return {"ok": True, "exit": x, "reason": reason}
    def evaluate_exits(self, prices, ts=None):
        closed = []
        for pid, pos in list(self.state["positions"].items()):
            p = (prices or {}).get(pos["token"]) or pos.get("last_price")
            if not p:
                continue
            if p >= pos["tp"]:
                closed.append(self.close_position(pid, p, "take_profit"))
            elif p <= pos["sl"]:
                closed.append(self.close_position(pid, p, "stop_loss"))
        return closed
    def record_equity(self, prices=None, ts=None):
        self.state["equity"].append([ts or time.time(), round(self.equity_value(prices), 4)])
        self.state["equity"] = self.state["equity"][-500:]
        self.save()
        return self.state["equity"][-1][1]
    def summary(self, prices=None):
        eq = self.equity_value(prices)
        unreal = sum(p["qty"] * ((prices or {}).get(p["token"]) or p.get("last_price") or p["entry_exec"]) - p["filled_notional"]
                     for p in self.state["positions"].values())
        from execution.paper_executor import max_drawdown
        mdd = max_drawdown([v for _, v in self.state["equity"]]) if self.state["equity"] else 0.0
        return {"cash": round(self.state["cash"], 4), "equity": round(eq, 4),
                "open_positions": len(self.state["positions"]), "open_exposure": round(self.open_exposure(), 4),
                "realized_pnl": round(self.state["realized_pnl"], 4), "unrealized_pnl": round(unreal, 4),
                "max_drawdown_pct": round(mdd, 2)}
'''
FILES["execution/paper_runner.py"] = '''# Paper runner — explicit PAPER execution circuit (opt-in via V4_PAPER_EXEC).
import sys, time
from core import feature_flags as FF
from execution.paper_portfolio import PaperPortfolio

def _scanner_scores(decision):
    for f in (decision.agent_findings or []):
        if f.get("agent") == "scanner":
            return f.get("scores") or {}
    return {}

def refresh(pf):
    prices = {}
    if pf.state["positions"]:
        from agents.scanner_agent import ScannerAgent
        ag = ScannerAgent()
        for pos in list(pf.state["positions"].values()):
            f = ag.safe_run(pos["token"], {})
            p = (f.scores or {}).get("price_usd") if f.status == "OK" else None
            if p:
                prices[pos["token"]] = p
    pf.mark(prices)
    closed = pf.evaluate_exits(prices)
    eq = pf.record_equity(prices)
    return prices, closed, eq

def print_summary(pf, prices, closed, eq):
    s = pf.summary(prices)
    print("--- PAPER PORTFOLIO (mode PAPER, isolated) ---")
    print("equity=$%s cash=$%s open=%d exposure=$%s" % (s["equity"], s["cash"], s["open_positions"], s["open_exposure"]))
    print("realized=$%s unrealized=$%s maxDD=%s%%" % (s["realized_pnl"], s["unrealized_pnl"], s["max_drawdown_pct"]))
    for c in closed:
        if c.get("ok"):
            print("closed(%s): pnl=$%s (%s%%)" % (c["reason"], round(c["exit"]["realized_pnl"], 4), round(c["exit"]["return_pct"], 2)))
    for pid, pos in pf.state["positions"].items():
        print("open: %s qty=%s entry=%s last=%s tp=%s sl=%s" % (
            pos["symbol"], round(pos["qty"], 6), round(pos["entry_exec"], 8),
            round(pos.get("last_price") or 0, 8), round(pos["tp"], 8), round(pos["sl"], 8)))

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not FF.V4_PAPER_EXEC:
        print("V4_PAPER_EXEC disabled. Export V4_PAPER_EXEC=true to enable PAPER execution.")
        return 2
    pf = PaperPortfolio()
    if argv and not argv[0].startswith("--"):
        from brain4 import runtime
        mint = argv[0].strip()
        d = runtime.build_engine().analyze(mint)
        sc = _scanner_scores(d)
        res = pf.open_position(d, sc.get("price_usd"), sc.get("liquidity_usd"), price_ts=time.time())
        print("decision=%s gate=%s -> open ok=%s %s" % (d.decision, d.risk_gate, res.get("ok"), res.get("reason", "")))
    prices, closed, eq = refresh(pf)
    print_summary(pf, prices, closed, eq)
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''
FILES["tests/test_v4_paper_portfolio.py"] = '''# Sprint 4B — paper portfolio tests (offline, temp files).
import os, tempfile, time, types, unittest
from execution.paper_portfolio import PaperPortfolio

def dec(gate="PASS", decision="BUY_CANDIDATE", token="T1", symbol="TEST"):
    return types.SimpleNamespace(risk_gate=gate, decision=decision, token_address=token, symbol=symbol)

def mk(tmp, **kw):
    return PaperPortfolio(state_path=os.path.join(tmp, "s.json"), trades_path=os.path.join(tmp, "t.jsonl"), **kw)

class TestPaperPortfolio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
    def tearDown(self):
        self.tmp.cleanup()
    def test_open_eligible(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        self.assertTrue(r["ok"])
        self.assertEqual(len(pf.state["positions"]), 1)
        self.assertLess(pf.state["cash"], pf.state["balance_initial"])
    def test_gate_block_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(gate="BLOCK"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "gate_not_pass")
    def test_not_buy_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(decision="WATCH"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "not_buy_decision")
    def test_stale_no_open(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time() - 9999)
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "stale_price")
    def test_max_positions(self):
        pf = mk(self.tmp, max_positions=1)
        pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        r = pf.open_position(dec(token="T2"), 1.0, 1_000_000, price_ts=time.time())
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "max_positions")
    def test_close_profit(self):
        pf = mk(self.tmp)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        pid = r["position"]["id"]
        c = pf.close_position(pid, 1.5, "manual")
        self.assertTrue(c["ok"])
        self.assertGreater(c["exit"]["realized_pnl"], 0)
        self.assertEqual(len(pf.state["positions"]), 0)
        self.assertGreater(pf.state["realized_pnl"], 0)
    def test_take_profit_auto(self):
        pf = mk(self.tmp, tp_pct=10)
        r = pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        closed = pf.evaluate_exits({"T1": 1.2})
        self.assertEqual(len(closed), 1)
        self.assertEqual(len(pf.state["positions"]), 0)
    def test_equity_and_persist(self):
        pf = mk(self.tmp)
        pf.open_position(dec(), 1.0, 1_000_000, price_ts=time.time())
        eq = pf.record_equity({"T1": 1.0})
        pf2 = PaperPortfolio(state_path=pf.state_path, trades_path=pf.trades_path)
        self.assertEqual(len(pf2.state["positions"]), 1)
        self.assertAlmostEqual(pf2.equity_value({"T1": 1.0}), eq, places=2)

if __name__ == "__main__":
    unittest.main()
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
    fp = "core/feature_flags.py"
    s = open(fp, encoding="utf-8").read()
    if "V4_PAPER_EXEC" not in s:
        open(fp, "a", encoding="utf-8").write('\nV4_PAPER_EXEC = _env_bool("V4_PAPER_EXEC", False)\n')
        print("updated:", fp)
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Sprint 4B" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 4B — PAPER execution circuit (isolated)\n'
                         '- execution/paper_portfolio.py — virtual balance/positions/PnL/equity/maxDD, limits (positions/exposure/per-trade/daily-loss), TP/SL, fail-closed on stale price.\n'
                         '- execution/paper_runner.py — opt-in via V4_PAPER_EXEC; own state paper2_state.json / paper2_trades.jsonl (PAPER), never legacy/DB.\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
