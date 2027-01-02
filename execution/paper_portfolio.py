# Paper Portfolio 2.0 — isolated virtual portfolio (PAPER mode), own balance/state.
import json, os, threading, time, uuid
from execution.paper_executor import simulate_entry, simulate_exit

DEFAULT_BALANCE = 1000.0
MAX_OPEN_POSITIONS = 5
MAX_EXPOSURE_FRACTION = 0.5
PER_TRADE_FRACTION = 0.08
DRAWDOWN_TRADE_FRACTION = 0.04   # пока счёт ниже стартового
DAILY_LOSS_LIMIT_PCT = 10.0
TAKE_PROFIT_PCT = 20.0
STOP_LOSS_PCT = 6.0
TRAIL_ARM_PCT = 12.0   # скользящий стоп включается после такого роста от входа
TRAIL_PCT = 6.0        # и держится на столько ниже максимума цены
MAX_PRICE_AGE_SEC = 120
COOLDOWN_SEC = 6 * 3600   # после продажи ботом монету не берём снова
AUTO_EXITS = ("stop_loss", "take_profit", "trailing_stop")
STATE_DEFAULT = "paper2_state.json"
TRADES_DEFAULT = "paper2_trades.jsonl"

# счёт меняют два потока сторожа: проверка стопов и покупки после поиска
ACCOUNT_LOCK = threading.RLock()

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
        tmp = self.state_path + ".tmp"   # читатель не должен увидеть половину файла
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, ensure_ascii=False)
        os.replace(tmp, self.state_path)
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
        token = getattr(decision, "token_address", "")
        if any(p.get("token") == token for p in self.state["positions"].values()):
            return {"ok": False, "reason": "already_open"}
        if now - self.state.get("cooldown", {}).get(token, 0) < COOLDOWN_SEC:
            return {"ok": False, "reason": "cooldown_after_exit"}
        if len(self.state["positions"]) >= self.max_positions:
            return {"ok": False, "reason": "max_positions"}
        self._roll_day()
        eq = self.equity_value()
        frac = self.per_trade_frac
        if eq < self.state.get("balance_initial", DEFAULT_BALANCE):
            frac = min(frac, DRAWDOWN_TRADE_FRACTION)
        notional = eq * frac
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
                _e = pos.get("entry_exec") or 0
                if isinstance(p, (int, float)) and p == p and p > 0 and (not _e or p / _e <= 50):
                    pos["last_price"] = p
        self.save()
    def close_position(self, pid, price, reason, ts=None):
        pos = self.state["positions"].get(pid)
        if not pos:
            return {"ok": False, "reason": "no_position"}
        entry = {"status": pos["status"], "qty": pos["qty"], "filled_notional": pos["filled_notional"],
                 "fees_paid": pos["fees_paid"]}
        x = simulate_exit(entry, price)
        _e = pos.get("entry_exec") or 0
        if not (isinstance(price, (int, float)) and price == price and price > 0) or (_e and price / _e > 50):
            return {"ok": False, "reason": "bad_price_feed"}
        if x["status"] != "CLOSED":
            return {"ok": False, "reason": x.get("reason", "exit_rejected")}
        if abs(x["realized_pnl"]) > pos["filled_notional"] * 10:
            return {"ok": False, "reason": "pnl_out_of_bounds"}
        self.state["cash"] += x["net_proceeds"]
        self.state["realized_pnl"] += x["realized_pnl"]
        self._roll_day()
        self.state["day_realized"] += x["realized_pnl"]
        del self.state["positions"][pid]
        if reason in AUTO_EXITS:
            now = ts or time.time()
            cool = {k: v for k, v in self.state.get("cooldown", {}).items() if now - v < COOLDOWN_SEC}
            cool[pos["token"]] = now
            self.state["cooldown"] = cool
        # fill far below the stop: keep a visible alert in the saved state
        if _e and price <= _e * (1 - 2 * self.sl_pct / 100.0):
            alerts = self.state.setdefault("alerts", [])
            alerts.append({"ts": ts or time.time(), "symbol": pos["symbol"], "type": "stop_gap",
                           "drop_pct": round((1 - price / _e) * 100.0, 1), "stop_pct": self.sl_pct,
                           "pnl": round(x["realized_pnl"], 2)})
            self.state["alerts"] = alerts[-20:]
        self._trade("CLOSE", {"position_id": pid, "symbol": pos["symbol"], "reason": reason,
                              "exec_price": x["exec_price"], "realized_pnl": x["realized_pnl"],
                              "return_pct": x["return_pct"]})
        self.save()
        return {"ok": True, "exit": x, "reason": reason}
    def _trail(self, pos, price):
        """Двигает стоп только вверх, за максимумом цены."""
        entry = pos.get("entry_exec") or 0
        armed = pos.get("peak")
        if not entry or (not armed and price < entry * (1 + TRAIL_ARM_PCT / 100.0)):
            return
        if price <= (armed or 0):
            return
        pos["peak"] = price
        pos["sl"] = max(pos["sl"], price * (1 - TRAIL_PCT / 100.0))
        self.save()
    def evaluate_exits(self, prices, ts=None):
        closed = []
        for pid, pos in list(self.state["positions"].items()):
            p = (prices or {}).get(pos["token"]) or pos.get("last_price")
            if not p:
                continue
            _e = pos.get("entry_exec") or 0
            if not (isinstance(p, (int, float)) and p == p and p > 0) or (_e and p / _e > 50):
                continue
            if p >= pos["tp"]:
                closed.append(self.close_position(pid, p, "take_profit"))
                continue
            self._trail(pos, p)
            if p <= pos["sl"]:
                closed.append(self.close_position(pid, p, "trailing_stop" if pos.get("peak") else "stop_loss"))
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
