# Strategy Agent — read-only история закрытых сделок нового бота; советует только при достаточной выборке.
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding
from execution.paper_portfolio import TRADES_DEFAULT

MIN_SAMPLE = 10

def summarize_history(lines):
    wins = losses = 0
    for line in lines:
        try:
            rec = json.loads(line)
            if rec.get("kind") != "CLOSE":
                continue
            pnl = float(rec["realized_pnl"])
        except (ValueError, TypeError, KeyError, AttributeError):
            continue   # битая строка не должна ломать историю
        if pnl > 0:
            wins += 1
        else:
            losses += 1
    total = wins + losses
    winrate = (wins / total) if total > 0 else None
    return {"wins": wins, "losses": losses, "total": total, "winrate": winrate}

class StrategyAgent(BaseAgent):
    name = "strategy"
    def __init__(self, trades_path=TRADES_DEFAULT):
        self.trades_path = trades_path
    def analyze(self, token_address, context):
        if not os.path.exists(self.trades_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no closed paper trades yet"])
        try:
            with open(self.trades_path, encoding="utf-8") as fh:
                s = summarize_history(fh)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        if s["total"] < MIN_SAMPLE:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA", scores=s,
                                warnings=["history sample %d < %d; no strategy recommendation" % (s["total"], MIN_SAMPLE)])
        wr = s["winrate"]
        if wr >= 0.55:
            rec, size = "momentum_follow", 1.0
        elif wr >= 0.45:
            rec, size = "cautious_momentum", 0.7
        else:
            rec, size = "defensive_watch", 0.5
        return AgentFinding(agent=self.name, status="OK",
                            scores={"historical_winrate": wr, "history_sample": s["total"],
                                    "recommended_strategy": rec, "size_coef_suggestion": size},
                            findings=["winrate=%s over %d trades -> %s (size_coef %s)" % (round(wr, 3), s["total"], rec, size)],
                            warnings=["recommendation only; active strategy NOT auto-changed"])
