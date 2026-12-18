# Risk Gate — independent FAIL-CLOSED circuit. Veto regardless of Opportunity Score.
from brain4.models import RiskAssessment, RiskLevel
MAX_DATA_AGE_SEC=120; MIN_LIQUIDITY_USD=8000; MIN_LP_LOCKED_PCT=80; MAX_TOP10_PCT=45; MAX_PRICE_IMPACT_PCT=5
RISK_GATE_VERSION="v4.0.1"
class RiskGate:
    def __init__(self, config=None):
        c = dict(max_age=MAX_DATA_AGE_SEC, min_liq=MIN_LIQUIDITY_USD, min_lp=MIN_LP_LOCKED_PCT, max_top10=MAX_TOP10_PCT, max_impact=MAX_PRICE_IMPACT_PCT)
        if config:
            c.update(config)
        self.c=c; self.version=RISK_GATE_VERSION
    def assess(self, safety_scores, market, sources):
        checks={}; blockers=[]; points=0.0
        def add(name, ok, detail, critical=False, weight=0):
            nonlocal points
            checks[name]={"passed":bool(ok),"detail":detail,"critical":critical}
            if not ok:
                points += weight
                if critical:
                    blockers.append(name)
        fresh=[s for s in sources if s.is_fresh(self.c["max_age"])]
        have_safety=any(s.source=="rugcheck" for s in fresh)
        have_market=any(s.source=="dexscreener" for s in fresh)
        add("data_freshness", bool(fresh), "no fresh sources", True, 40)
        add("safety_data_present", have_safety, "rugcheck missing/stale", True, 30)
        add("market_data_present", have_market, "dexscreener missing/stale", True, 20)
        add("mint_authority", safety_scores.get("mint_enabled") is False, "mint enabled/unknown", True, 25)
        add("freeze_authority", safety_scores.get("freeze_enabled") is False, "freeze enabled/unknown", True, 25)
        liq=market.get("liquidity_usd")
        add("liquidity", liq is not None and liq>=self.c["min_liq"], "liq=%s"%liq, True, 15)
        lp=safety_scores.get("lp_locked_pct")
        add("lp_lock", lp is not None and lp>=self.c["min_lp"], "lp=%s"%lp, False, 10)
        t10=safety_scores.get("top10_pct")
        add("holder_concentration", t10 is None or t10<=self.c["max_top10"], "top10=%s"%t10, False, 10)
        imp=market.get("price_impact_pct")
        add("price_impact", imp is None or imp<=self.c["max_impact"], "imp=%s"%imp, False, 10)
        score=min(100.0,points)
        if blockers:
            gate="INSUFFICIENT_DATA" if not (have_safety and have_market) else "BLOCK"
            level=RiskLevel.CRITICAL.value
        elif score>=30: gate,level="BLOCK",RiskLevel.HIGH.value
        elif score>=10: gate,level="PASS",RiskLevel.MEDIUM.value
        else: gate,level="PASS",RiskLevel.LOW.value
        return RiskAssessment(level=level,score=score,gate=gate,checks=checks,blockers=blockers)
