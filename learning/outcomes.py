# Outcome labeling + summary math for self-learning (pure, testable).
BUY_TYPES = {"BUY_CANDIDATE", "STRONG_BUY_CANDIDATE"}
REJECT_TYPES = {"REJECT"}

def forward_return(price_at, price_now):
    if not price_at or price_at <= 0 or price_now is None or price_now <= 0:
        return None
    return (price_now - price_at) / price_at * 100.0

def label_decision(status, fwd, win_threshold=5.0):
    if fwd is None:
        return "UNKNOWN"
    if status in BUY_TYPES:
        if fwd >= win_threshold:
            return "WIN"
        if fwd < 0:
            return "FALSE_POSITIVE"
        return "NEUTRAL"
    if status in REJECT_TYPES:
        if fwd <= 0:
            return "CORRECT_REJECT"
        if fwd >= win_threshold:
            return "FALSE_NEGATIVE"
        return "NEUTRAL"
    return "NEUTRAL"

def summarize(evals):
    evaluated = [e for e in evals if e.get("label") not in (None, "UNKNOWN")]
    buy = [e for e in evaluated if e.get("kind") == "buy"]
    wins = sum(1 for e in buy if e["label"] == "WIN")
    fps = sum(1 for e in buy if e["label"] == "FALSE_POSITIVE")
    fns = sum(1 for e in evaluated if e["label"] == "FALSE_NEGATIVE")
    corr = sum(1 for e in evaluated if e["label"] in ("WIN", "CORRECT_REJECT"))
    by_strat = {}
    for e in evaluated:
        v = e.get("strategy_version") or "unknown"
        b = by_strat.setdefault(v, {"n": 0, "wins": 0})
        b["n"] += 1
        if e["label"] == "WIN":
            b["wins"] += 1
    return {"total": len(evals), "evaluated": len(evaluated), "buy_evaluated": len(buy),
            "wins": wins, "false_positives": fps, "false_negatives": fns,
            "win_rate": round(wins / len(buy), 3) if buy else None,
            "accuracy": round(corr / len(evaluated), 3) if evaluated else None,
            "by_strategy": by_strat}
