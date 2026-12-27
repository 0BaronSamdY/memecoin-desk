# Paper Execution Engine 2.0 (Sprint 4A) — realistic isolated simulation.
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
