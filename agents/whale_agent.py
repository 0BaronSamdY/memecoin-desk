# Whale Agent — honest INSUFFICIENT_DATA until a verified smart-wallet source exists.
from agents.base import BaseAgent
from brain4.models import AgentFinding

class WhaleAgent(BaseAgent):
    name = "whale"
    def analyze(self, token_address, context):
        return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA", scores={},
                            findings=["no verified smart-wallet / whale source configured"],
                            warnings=["whale_activity: INSUFFICIENT_DATA (no verified source)"])
