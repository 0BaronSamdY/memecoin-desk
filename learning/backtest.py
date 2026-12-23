# Backtest + walk-forward over evaluated decisions. Read-only; never applies weights.
from brain4.scoring_engine import ScoringEngine, MIN_COVERAGE

def take_trade(metrics, weights, thresholds, gate):
    if gate != "PASS" or not metrics:
        return False
    r = ScoringEngine(weights=weights).score(metrics)
    if r["coverage"] < MIN_COVERAGE:
        return False
    return r["score"] >= thresholds.get("buy", 60)

def stats(evals, decisions_by_id, weights, thresholds):
    taken = []
    for e in evals:
        if e.get("source") == "PAPER":
            continue
        d = decisions_by_id.get(e.get("decision_id"))
        if not d:
            continue
        if not take_trade(d.get("metrics_used"), weights, thresholds, d.get("risk_gate")):
            continue
        taken.append(e)
    wins = [e for e in taken if e["label"] == "WIN"]
    losses = [e for e in taken if e["label"] == "FALSE_POSITIVE"]
    gw = sum(e.get("forward_return_pct") or 0 for e in wins)
    gl = abs(sum(e.get("forward_return_pct") or 0 for e in losses))
    rets = [e.get("forward_return_pct") or 0 for e in taken]
    exp = (sum(rets) / len(rets)) if rets else 0.0
    eq = 100.0; peak = 100.0; mdd = 0.0
    for r in rets:
        eq *= (1 + (r / 100.0) * 0.1); peak = max(peak, eq)  # 10% position sizing, matches paper
        if peak > 0:
            mdd = max(mdd, (peak - eq) / peak * 100.0)
    return {"taken": len(taken), "wins": len(wins), "losses": len(losses),
            "win_rate": round(len(wins) / len(taken), 3) if taken else None,
            "profit_factor": round(gw / gl, 3) if gl > 0 else None,
            "expectancy_pct": round(exp, 3), "max_drawdown_pct": round(mdd, 2)}

def walk_forward(evals, decisions_by_id, cand_w, act_w, cand_th, act_th, split=0.7):
    ev = [e for e in evals if e.get("source") != "PAPER" and decisions_by_id.get(e.get("decision_id"))]
    ev.sort(key=lambda e: decisions_by_id[e["decision_id"]].get("timestamp") or 0)
    if not ev:
        return None
    k = int(len(ev) * split)
    ins, oos = ev[:k], ev[k:]
    return {"in_sample": {"candidate": stats(ins, decisions_by_id, cand_w, cand_th),
                          "active": stats(ins, decisions_by_id, act_w, act_th)},
            "out_of_sample": {"candidate": stats(oos, decisions_by_id, cand_w, cand_th),
                              "active": stats(oos, decisions_by_id, act_w, act_th)}}

def overfit_flag(wf):
    if not wf:
        return False
    ci = wf["in_sample"]["candidate"]["win_rate"]; ai = wf["in_sample"]["active"]["win_rate"]
    co = wf["out_of_sample"]["candidate"]["win_rate"]; ao = wf["out_of_sample"]["active"]["win_rate"]
    if None in (ci, ai, co, ao):
        return False
    return (ci - ai) > 0.05 and (co - ao) < 0.0
