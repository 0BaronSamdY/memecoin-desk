# Portfolio Agent — read-only paper2_state.json (счёт нового бота). Только сведения:
# сами лимиты проверяет PaperPortfolio.open_position.
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding
from execution.paper_portfolio import MAX_EXPOSURE_FRACTION, MAX_OPEN_POSITIONS, STATE_DEFAULT

def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0

def summarize_positions(state):
    positions = list((state.get("positions") or {}).values())
    exposure = sum(_f(p.get("filled_notional")) for p in positions)
    return {"open_positions": len(positions), "exposure_usd": round(exposure, 4)}

class PortfolioAgent(BaseAgent):
    name = "portfolio"
    def __init__(self, state_path=STATE_DEFAULT):
        self.state_path = state_path
    def analyze(self, token_address, context):
        if not os.path.exists(self.state_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no %s found (paper portfolio empty)" % self.state_path])
        try:
            with open(self.state_path, encoding="utf-8") as fh:
                state = json.load(fh)
            s = summarize_positions(state)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        # стоимость счёта: деньги + вложенное (по цене входа)
        total = _f(state.get("cash")) + s["exposure_usd"]
        warns = []
        if s["open_positions"] >= MAX_OPEN_POSITIONS:
            warns.append("open positions %d >= limit %d" % (s["open_positions"], MAX_OPEN_POSITIONS))
        if total > 0 and s["exposure_usd"] >= total * MAX_EXPOSURE_FRACTION:
            warns.append("exposure $%s >= %d%% of account" % (round(s["exposure_usd"], 2), MAX_EXPOSURE_FRACTION * 100))
        return AgentFinding(agent=self.name, status="OK", scores=s,
                            findings=["open=%d exposure=$%s" % (s["open_positions"], round(s["exposure_usd"], 2))],
                            warnings=warns)
