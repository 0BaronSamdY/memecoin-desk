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
        ctx = context if context is not None else {}
        ordered = sorted(self._agents.values(), key=lambda a: (getattr(a, "priority", 10), a.name))
        out = []
        for a in ordered:
            f = a.safe_run(token_address, ctx)
            out.append(f)
            if f.status == "OK" and f.scores:
                ctx[a.name] = f.scores
        return out
    def status(self):
        return {n:{"registered":True} for n in self.names()}
