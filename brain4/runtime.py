# Shared runtime — single agent registry wiring for CLI and API (no duplicate processes).
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine
from agents.scanner_agent import ScannerAgent
from agents.safety_agent import SafetyAgent
from agents.momentum_agent import MomentumAgent
from agents.liquidity_agent import LiquidityAgent
from agents.market_agent import MarketAgent
from agents.whale_agent import WhaleAgent
from agents.strategy_agent import StrategyAgent
from agents.portfolio_agent import PortfolioAgent

def build_registry():
    reg = AgentRegistry()
    reg.register(ScannerAgent())     # priority 0: fills context first
    reg.register(MomentumAgent())
    reg.register(LiquidityAgent())
    reg.register(MarketAgent())
    reg.register(SafetyAgent())
    reg.register(WhaleAgent())
    reg.register(StrategyAgent())
    reg.register(PortfolioAgent())
    return reg

def agent_names():
    return build_registry().names()

def build_engine(log_path=None):
    reg = build_registry()
    from brain4.scoring_engine import ScoringEngine
    from learning.strategy_store import get_active
    act = get_active()
    sc = ScoringEngine(weights=act["weights"], version=act["version"])
    if log_path:
        return DecisionEngine(reg, scoring=sc, log_path=log_path)
    return DecisionEngine(reg, scoring=sc)
