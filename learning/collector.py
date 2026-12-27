# Collect decision outcomes from SHADOW log + PAPER trades (read-only).
import json, os, time
from learning.outcomes import forward_return, label_decision, BUY_TYPES, REJECT_TYPES

def load_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
    return out

def price_at_decision(dec):
    for f in (dec.get("agent_findings") or []):
        if f.get("agent") == "scanner":
            p = (f.get("scores") or {}).get("price_usd")
            if p:
                return float(p)
    return None

def collect_shadow(decisions, fetch_price, horizon_sec, now=None, win_threshold=5.0):
    now = now or time.time()
    out = []
    for d in decisions:
        ts = d.get("timestamp") or 0
        if (now - ts) < horizon_sec:
            continue
        p0 = price_at_decision(d)
        if not p0:
            continue
        tok = d.get("token_address") or d.get("token")
        p1 = fetch_price(tok)
        fwd = forward_return(p0, p1)
        st = d.get("decision")
        out.append({"decision_id": d.get("decision_id"), "token": tok,
                    "symbol": d.get("symbol"), "status": st, "source": "SHADOW",
                    "horizon_sec": horizon_sec, "price_at": p0, "price_now": p1,
                    "forward_return_pct": fwd, "label": label_decision(st, fwd, win_threshold),
                    "kind": ("buy" if st in BUY_TYPES else "reject" if st in REJECT_TYPES else "other"),
                    "strategy_version": d.get("strategy_version")})
    return out

def collect_paper(trades):
    opens = {}; out = []
    for t in trades:
        if t.get("kind") == "OPEN":
            opens[t.get("position_id")] = t
        elif t.get("kind") == "CLOSE":
            o = opens.get(t.get("position_id"))
            pnl = t.get("realized_pnl") or 0.0
            lab = "WIN" if pnl > 0 else ("FALSE_POSITIVE" if pnl < 0 else "NEUTRAL")
            out.append({"position_id": t.get("position_id"), "symbol": t.get("symbol"),
                        "source": "PAPER", "realized_pnl": pnl, "return_pct": t.get("return_pct"),
                        "label": lab, "kind": "buy",
                        "status": (o or {}).get("decision", "BUY_CANDIDATE"),
                        "strategy_version": "paper"})
    return out

def agent_reliability(decisions):
    stats = {}
    for d in decisions:
        for f in (d.get("agent_findings") or []):
            a = f.get("agent"); st = f.get("status")
            s = stats.setdefault(a, {"OK": 0, "ERROR": 0, "INSUFFICIENT_DATA": 0})
            s[st] = s.get(st, 0) + 1
    return stats
