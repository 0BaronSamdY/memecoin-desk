# Liquidity Agent — AMM constant-product impact ESTIMATE + depth/volume score.
from agents.base import BaseAgent
from brain4.models import AgentFinding
from brain4.scoring_engine import normalize, clamp

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def estimate_price_impact_pct(liquidity_usd, trade_usd):
    # Constant-product estimate; DexScreener liquidity ~ total pool TVL, one side ~ liq/2.
    if liquidity_usd is None or liquidity_usd <= 0 or trade_usd is None or trade_usd <= 0:
        return None
    reserve = liquidity_usd / 2.0
    return clamp(100.0 * trade_usd / (reserve + trade_usd), 0.0, 100.0)

class LiquidityAgent(BaseAgent):
    name = "liquidity"
    def __init__(self, trade_usd=50.0):
        self.trade_usd = trade_usd
    def analyze(self, token_address, context):
        sc = (context or {}).get("scanner") or {}
        if not sc:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["scanner data unavailable for liquidity"])
        liq = _f(sc.get("liquidity_usd"))
        vol = _f(sc.get("volume_24h_usd"))
        impact = estimate_price_impact_pct(liq, self.trade_usd)
        liq_score = normalize(liq, 0, 100000)
        vol_score = normalize(vol, 0, 50000)
        if liq_score is not None and vol_score is not None:
            liq_combined = clamp(0.7 * liq_score + 0.3 * vol_score)
        else:
            liq_combined = liq_score if liq_score is not None else vol_score
        warns = ["price_impact is ESTIMATE (AMM x*y=k), not measured depth"]
        ratio = (vol / liq) if (liq and liq > 0 and vol is not None) else None
        if ratio is not None and ratio > 50:
            warns.append("volume/liquidity ratio %s unusually high (possible wash trading)" % round(ratio, 1))
        return AgentFinding(agent=self.name, status="OK",
                            scores={"liquidity": liq_combined, "price_impact_pct": impact,
                                    "liquidity_usd": liq, "volume_24h_usd": vol, "vol_liq_ratio": ratio},
                            findings=["liq=$%s vol24=$%s impact_est=%s%%" % (liq, vol, impact)],
                            warnings=warns)
