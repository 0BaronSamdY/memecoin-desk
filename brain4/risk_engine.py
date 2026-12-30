# Independent Risk Engine (Sprint 3) — extended checks + anomaly detection.
# Fail-closed; veto power; never fabricates. Separate from Opportunity scoring.
from brain4.models import RiskLevel

RISK_ENGINE_VERSION = "v3.0.1"
MAX_DATA_AGE_SEC = 120
MIN_LIQUIDITY_USD = 8000
MAX_TOP10_PCT = 45
MAX_INSIDER_PCT = 20
VOL_LIQ_SUS = 30
VOL_LIQ_HIGH = 50
SPIKE_M5_PCT = 20
SPIKE_H1_PCT = 50

class RiskEngine:
    def __init__(self, config=None):
        c = dict(max_age=MAX_DATA_AGE_SEC, min_liq=MIN_LIQUIDITY_USD, max_top10=MAX_TOP10_PCT,
                 max_insider=MAX_INSIDER_PCT, vol_sus=VOL_LIQ_SUS, vol_high=VOL_LIQ_HIGH,
                 spike_m5=SPIKE_M5_PCT, spike_h1=SPIKE_H1_PCT)
        if config:
            c.update(config)
        self.c = c
        self.version = RISK_ENGINE_VERSION
    def evaluate(self, scores, market, sources):
        checks = {}; anomalies = []; blockers = []; points = 0.0
        fresh = [s for s in sources if s.is_fresh(self.c["max_age"])]
        have_safety = any(s.source == "rugcheck" for s in fresh)
        have_market = any(s.source == "dexscreener" for s in fresh)
        checks["data_freshness"] = bool(fresh)
        checks["safety_data"] = have_safety
        checks["market_data"] = have_market
        if not fresh:
            blockers.append("data_freshness"); points += 40
        if not have_safety:
            blockers.append("safety_data"); points += 30
        if not have_market:
            blockers.append("market_data"); points += 20
        mint = scores.get("mint_enabled"); freeze = scores.get("freeze_enabled")
        checks["mint_authority"] = mint is False
        checks["freeze_authority"] = freeze is False
        if mint is not False:
            blockers.append("mint_authority"); points += 25
        if freeze is not False:
            blockers.append("freeze_authority"); points += 25
        liq = market.get("liquidity_usd")
        if liq is None:
            liq = scores.get("liquidity_usd")
        checks["liquidity"] = liq is not None and liq >= self.c["min_liq"]
        if not checks["liquidity"]:
            blockers.append("liquidity"); points += 15
        sell = scores.get("sellability_risk")
        checks["sellability"] = sell is not True
        if sell is True:
            blockers.append("sellability_honeypot"); points += 30
        top10 = scores.get("top10_pct"); insider = scores.get("insider_pct"); lp = scores.get("lp_locked_pct")
        checks["holder_concentration"] = top10 is None or top10 <= self.c["max_top10"]
        checks["insider_allocation"] = insider is None or insider <= self.c["max_insider"]
        checks["lp_lock"] = lp is not None and lp >= 80
        if lp is None or lp < 80:
            blockers.append("lp_lock"); points += 10
        if top10 is not None and top10 > self.c["max_top10"]:
            points += 10
        if insider is not None and insider > self.c["max_insider"]:
            points += 15
            anomalies.append("insider/dev allocation high: %s%%" % round(insider, 1))
        ratio = scores.get("vol_liq_ratio")
        if ratio is not None and ratio > self.c["vol_high"]:
            points += 15
            anomalies.append("volume/liquidity extreme %s (possible wash trading)" % round(ratio, 1))
        elif ratio is not None and ratio > self.c["vol_sus"]:
            points += 8
            anomalies.append("volume/liquidity elevated %s" % round(ratio, 1))
        m5 = scores.get("price_change_m5"); h1 = scores.get("price_change_h1")
        if m5 is not None and abs(m5) >= self.c["spike_m5"]:
            points += 8
            anomalies.append("price spike m5 %s%%" % m5)
        if h1 is not None and abs(h1) >= self.c["spike_h1"]:
            points += 10
            anomalies.append("price spike h1 %s%%" % h1)
        score = min(100.0, points)
        if blockers:
            gate = "INSUFFICIENT_DATA" if not (have_safety and have_market) else "BLOCK"
            level = RiskLevel.CRITICAL.value
        elif score >= 30:
            gate, level = "BLOCK", RiskLevel.HIGH.value
        elif score >= 10:
            gate, level = "PASS", RiskLevel.MEDIUM.value
        elif anomalies:
            gate, level = "PASS", RiskLevel.MEDIUM.value
        else:
            gate, level = "PASS", RiskLevel.LOW.value
        return {"level": level, "score": score, "gate": gate, "checks": checks,
                "anomalies": anomalies, "blockers": blockers, "version": self.version}
