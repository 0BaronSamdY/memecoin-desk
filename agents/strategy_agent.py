# Strategy Agent — read-only legacy brain.json history; recommends only with sufficient sample.
import json, os
from agents.base import BaseAgent
from brain4.models import AgentFinding

MIN_SAMPLE = 10

def summarize_history(data):
    wins = losses = 0
    def walk(o):
        nonlocal wins, losses
        if isinstance(o, dict):
            w = o.get("wins"); l = o.get("losses")
            if isinstance(w, (int, float)) and isinstance(l, (int, float)):
                wins += int(w); losses += int(l)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(data)
    total = wins + losses
    winrate = (wins / total) if total > 0 else None
    return {"wins": wins, "losses": losses, "total": total, "winrate": winrate}

class StrategyAgent(BaseAgent):
    name = "strategy"
    def __init__(self, brain_path="brain.json"):
        self.brain_path = brain_path
    def analyze(self, token_address, context):
        if not os.path.exists(self.brain_path):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no legacy brain.json history found"])
        try:
            with open(self.brain_path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e))
        s = summarize_history(data)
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
