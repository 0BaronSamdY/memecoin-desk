# BaseAgent — single contract: structured result + error capture.
import time
from abc import ABC, abstractmethod
from brain4.models import AgentFinding
class BaseAgent(ABC):
    name="base"
    priority = 10
    @abstractmethod
    def analyze(self, token_address, context):
        raise NotImplementedError
    def safe_run(self, token_address, context=None):
        t0=time.time()
        try:
            f=self.analyze(token_address, context or {})
            if not isinstance(f, AgentFinding):
                raise TypeError("agent must return AgentFinding")
            f.duration_ms=int((time.time()-t0)*1000)
            return f
        except Exception as e:
            return AgentFinding(agent=self.name,status="ERROR",error="%s: %s"%(type(e).__name__,e),duration_ms=int((time.time()-t0)*1000))
