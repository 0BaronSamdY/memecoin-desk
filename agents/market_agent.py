# Market Agent — broad market via SOL/USDC (DexScreener), TTL cache to respect rate limits.
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import normalize

SOL_MINT = "So11111111111111111111111111111111111111112"
DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/"
CACHE_TTL = 60.0

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def classify_market(h24, h6):
    if h6 is not None and abs(h6) >= 8:
        cond = "VOLATILE"
    elif h24 is not None and h24 > 2:
        cond = "UPTREND"
    elif h24 is not None and h24 < -2:
        cond = "DOWNTREND"
    elif h24 is not None:
        cond = "SIDEWAYS"
    else:
        cond = "UNKNOWN"
    trend = normalize(h24, -10, 10) if h24 is not None else normalize(h6, -8, 8)
    return cond, trend

class MarketAgent(BaseAgent):
    name = "market"
    def __init__(self, timeout=10, ttl=CACHE_TTL):
        self.timeout = timeout
        self.ttl = ttl
        self._cache = None
        self._cache_ts = 0.0
    def _fetch(self):
        r = requests.get(DEX_URL + SOL_MINT, timeout=self.timeout)
        r.raise_for_status()
        data = r.json()
        pairs = [p for p in (data.get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"]
        if not pairs:
            return None
        return max(pairs, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0)
    def analyze(self, token_address, context):
        now = time.time()
        pair = None
        if self._cache is not None and (now - self._cache_ts) <= self.ttl:
            pair = self._cache
        else:
            try:
                pair = self._fetch()
                if pair is not None:
                    self._cache = pair
                    self._cache_ts = now
            except Exception as e:
                return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                                    sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        if pair is None:
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                                warnings=["no SOL market pair available"],
                                sources=[SourceMeta("dexscreener", now, DataStatus.UNAVAILABLE.value, 0.0)])
        pc = pair.get("priceChange") or {}
        h24 = _f(pc.get("h24")); h6 = _f(pc.get("h6"))
        cond, trend = classify_market(h24, h6)
        age = now - self._cache_ts
        status = DataStatus.LIVE.value if age <= 5 else DataStatus.CACHED.value
        quality = 1.0 if status == DataStatus.LIVE.value else 0.9
        return AgentFinding(agent=self.name, status="OK",
                            scores={"market_trend": trend, "market_condition": cond,
                                    "sol_h24": h24, "sol_h6": h6},
                            findings=["SOL h24=%s h6=%s -> %s" % (h24, h6, cond)],
                            sources=[SourceMeta("dexscreener", self._cache_ts, status, quality)])
