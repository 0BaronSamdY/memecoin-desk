# Scanner Agent — real DexScreener market snapshot (single token). No fabricated data.
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import normalize, clamp

DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/"

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def pair_to_scores(pair):
    pc = pair.get("priceChange") or {}
    h1 = _f(pc.get("h1")); h6 = _f(pc.get("h6")); h24 = _f(pc.get("h24"))
    tx = (pair.get("txns") or {}).get("h1") or {}
    buys = _f(tx.get("buys")) or 0.0
    sells = _f(tx.get("sells")) or 0.0
    total = buys + sells
    buy_ratio = (buys / total) if total > 0 else None
    pm = normalize(h1, -20, 40)
    bp = (buy_ratio * 100.0) if buy_ratio is not None else None
    if pm is not None and bp is not None:
        momentum = clamp(0.6 * pm + 0.4 * bp)
    elif pm is not None:
        momentum = pm
    elif bp is not None:
        momentum = bp
    else:
        momentum = None
    trend = normalize(h6, -25, 25) if h6 is not None else normalize(h24, -50, 50)
    if h1 is not None and abs(h1) >= 15:
        cond = "VOLATILE"
    elif h6 is not None and h6 > 3:
        cond = "UPTREND"
    elif h6 is not None and h6 < -3:
        cond = "DOWNTREND"
    elif h6 is not None:
        cond = "SIDEWAYS"
    else:
        cond = "UNKNOWN"
    return {
        "symbol": (pair.get("baseToken") or {}).get("symbol") or "",
        "price_usd": _f(pair.get("priceUsd")),
        "liquidity_usd": _f((pair.get("liquidity") or {}).get("usd")),
        "volume_24h_usd": _f((pair.get("volume") or {}).get("h24")),
        "momentum": momentum,
        "market_trend": trend,
        "market_condition": cond,
        "price_change_h1": h1,
        "price_change_h6": h6,
        "price_change_h24": h24,
        "buys_h1": buys,
        "sells_h1": sells,
        "pair_address": pair.get("pairAddress") or "",
    }

class ScannerAgent(BaseAgent):
    name = "scanner"
    priority = 0
    def __init__(self, timeout=10):
        self.timeout = timeout
    def analyze(self, token_address, context):
        now = time.time()
        try:
            r = requests.get(DEX_URL + token_address, timeout=self.timeout)
            if r.status_code == 429:
                return AgentFinding(agent=self.name, status="ERROR", error="dexscreener 429 rate limit",
                    sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        pairs = [p for p in (data.get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
        if not pairs:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                warnings=["no solana pairs found on dexscreener"],
                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        best = max(pairs, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0)
        scores = pair_to_scores(best)
        # возраст монеты считаем по самому старому пулу, а не по самому крупному
        born = [t for t in (_f(p.get("pairCreatedAt")) for p in pairs) if t]
        scores["age_hours"] = (now - min(born) / 1000.0) / 3600.0 if born else None
        findings = ["pair=%s dex=%s liq=$%s vol24=$%s" % (
            scores["pair_address"], best.get("dexId", ""), scores["liquidity_usd"], scores["volume_24h_usd"])]
        return AgentFinding(agent=self.name, status="OK", scores=scores, findings=findings,
            sources=[SourceMeta("dexscreener", now, DataStatus.LIVE.value, 1.0)])
