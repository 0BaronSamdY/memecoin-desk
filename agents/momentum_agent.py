# Momentum Agent — refined momentum from Scanner data (no extra HTTP).
from agents.base import BaseAgent
from brain4.models import AgentFinding
from brain4.scoring_engine import normalize, clamp

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def compute_momentum(scores):
    h1 = _f(scores.get("price_change_h1"))
    h6 = _f(scores.get("price_change_h6"))
    m5 = _f(scores.get("price_change_m5"))
    buys = _f(scores.get("buys_h1")) or 0.0
    sells = _f(scores.get("sells_h1")) or 0.0
    total = buys + sells
    bp = (buys / total * 100.0) if total > 0 else None
    pm = normalize(h1, -20, 40)
    signs = [x for x in (m5, h1, h6) if x is not None]
    if len(signs) >= 2 and all(x > 0 for x in signs):
        align = 100.0
    elif len(signs) >= 2 and all(x < 0 for x in signs):
        align = 0.0
    else:
        align = 50.0
    parts = []
    if pm is not None:
        parts.append((0.5, pm))
    if bp is not None:
        parts.append((0.3, bp))
    parts.append((0.2, align))
    wsum = sum(w for w, _ in parts)
    momentum = clamp(sum(w * v for w, v in parts) / wsum) if wsum else None
    fading = bool(h1 is not None and h6 is not None and h6 > 0 and h1 < h6 * 0.5)
    return {"momentum": momentum, "buy_pressure_h1": bp, "alignment": align, "momentum_fading": fading}

class MomentumAgent(BaseAgent):
    name = "momentum"
    def analyze(self, token_address, context):
        sc = (context or {}).get("scanner") or {}
        if not sc:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["scanner data unavailable for momentum"])
        m = compute_momentum(sc)
        warns = []
        if m["momentum_fading"]:
            warns.append("momentum fading: h1 weaker than h6")
        return AgentFinding(agent=self.name, status="OK", scores=m,
                            findings=["momentum=%s buy_pressure=%s align=%s" % (
                                m["momentum"], m["buy_pressure_h1"], m["alignment"])],
                            warnings=warns)
