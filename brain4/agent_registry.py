# Agent Registry — pluggable agents without rewriting the core.
class AgentRegistry:
    def __init__(self):
        self._agents={}
    def register(self, agent):
        if agent.name in self._agents:
            raise ValueError("agent exists: %s"%agent.name)
        self._agents[agent.name]=agent
    def names(self):
        return sorted(self._agents)
    def run_all(self, token_address, context=None):
        return [self._agents[n].safe_run(token_address, context or {}) for n in self.names()]
    def status(self):
        return {n:{"registered":True} for n in self.names()}
