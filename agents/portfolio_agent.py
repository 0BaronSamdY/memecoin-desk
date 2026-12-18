# Portfolio Agent — read-only paper_state.json; exposure/position checks (soft limits).
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding

MAX_OPEN_POSITIONS = 10
MAX_EXPOSURE_USD = 1000.0

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def summarize_positions(state):
    positions = []
    def walk(o):
        if isinstance(o, dict):
            if ("entry_price" in o or "entry" in o) and ("size" in o or "amount" in o or "qty" in o):
                positions.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(state)
    exposure = 0.0
    for p in positions:
        size = _f(p.get("size") or p.get("amount") or p.get("qty")) or 0.0
        entry = _f(p.get("entry_price") or p.get("entry")) or 0.0
        exposure += size * entry
    return {"open_positions": len(positions), "exposure_usd": exposure}

class PortfolioAgent(BaseAgent):
    name = "portfolio"
    def __init__(self, state_path="paper_state.json", max_positions=MAX_OPEN_POSITIONS, max_exposure=MAX_EXPOSURE_USD):
        self.state_path = state_path
        self.max_positions = max_positions
        self.max_exposure = max_exposure
    def analyze(self, token_address, context):
        if not os.path.exists(self.state_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no paper_state.json found (paper portfolio empty)"])
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                state = json.load(fh)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        s = summarize_positions(state)
        warns = []
        if s["open_positions"] >= self.max_positions:
            warns.append("open positions %d >= limit %d" % (s["open_positions"], self.max_positions))
        if s["exposure_usd"] >= self.max_exposure:
            warns.append("exposure $%s >= limit $%s" % (round(s["exposure_usd"], 2), self.max_exposure))
        return AgentFinding(agent=self.name, status="OK", scores=s,
                            findings=["open=%d exposure=$%s" % (s["open_positions"], round(s["exposure_usd"], 2))],
                            warnings=warns)
