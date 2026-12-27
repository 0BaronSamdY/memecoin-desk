# Brain Models — strict data contracts. stdlib dataclasses: zero new deps
# (pydantic-core requires Rust build on Android/Termux).
import time, uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
def _enum_safe(o):
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, dict):
        return {k: _enum_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_enum_safe(v) for v in o]
    return o
class DataStatus(str, Enum):
    LIVE="LIVE_DATA"; CACHED="CACHED_DATA"; STALE="STALE_DATA"; DEMO="DEMO_DATA"; UNAVAILABLE="UNAVAILABLE"; INSUFFICIENT="INSUFFICIENT_DATA"
class RiskLevel(str, Enum):
    LOW="LOW"; MEDIUM="MEDIUM"; HIGH="HIGH"; CRITICAL="CRITICAL"
class DecisionStatus(str, Enum):
    STRONG_BUY="STRONG_BUY_CANDIDATE"; BUY="BUY_CANDIDATE"; WATCH="WATCH"; HOLD="HOLD"; SELL="SELL_CANDIDATE"; REJECT="REJECT"; INSUFFICIENT="INSUFFICIENT_DATA"
class MarketCondition(str, Enum):
    UPTREND="UPTREND"; DOWNTREND="DOWNTREND"; SIDEWAYS="SIDEWAYS"; VOLATILE="VOLATILE"; UNKNOWN="UNKNOWN"
@dataclass
class SourceMeta:
    source: str
    timestamp: float
    status: str = DataStatus.LIVE.value
    quality: float = 1.0
    def age_sec(self, now=None):
        return max(0.0, (now or time.time()) - self.timestamp)
    def is_fresh(self, max_age_sec):
        return self.status in (DataStatus.LIVE.value, DataStatus.CACHED.value) and self.age_sec() <= max_age_sec
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class AgentFinding:
    agent: str
    status: str = "OK"
    scores: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    error: str = ""
    duration_ms: int = 0
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class RiskAssessment:
    level: str = RiskLevel.LOW.value
    score: float = 0.0
    gate: str = "PASS"
    checks: dict = field(default_factory=dict)
    blockers: list = field(default_factory=list)
    def to_dict(self):
        return _enum_safe(asdict(self))
@dataclass
class Decision:
    token_address: str
    symbol: str = ""
    decision_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: float = field(default_factory=time.time)
    opportunity_score: float = 0.0
    opportunity_category: str = "LOW OPPORTUNITY"
    risk_score: float = 0.0
    risk_level: str = RiskLevel.LOW.value
    confidence: float = 0.0
    market_condition: str = MarketCondition.UNKNOWN.value
    decision: str = DecisionStatus.INSUFFICIENT.value
    explanation: str = ""
    agent_findings: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    data_quality: float = 0.0
    data_freshness_sec: float = 0.0
    risk_gate: str = "INSUFFICIENT_DATA"
    strategy_version: str = ""
    weights_version: str = ""
    trading_mode: str = "SHADOW"
    metrics_used: dict = field(default_factory=dict)
    def to_dict(self):
        return _enum_safe(asdict(self))
