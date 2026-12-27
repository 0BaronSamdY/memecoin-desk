# Opportunity Scoring Engine v4.0.1 — versioned weights; missing data != zero.
WEIGHTS_VERSION = "v4.0.1"
DEFAULT_WEIGHTS = {"momentum":20,"volume":15,"liquidity":20,"market_trend":15,"holder_distribution":10,"whale_activity":10,"token_safety":10}
CATEGORIES = ((90,"VERY HIGH"),(75,"HIGH"),(60,"GOOD"),(40,"MODERATE"),(0,"LOW OPPORTUNITY"))
MIN_COVERAGE = 0.55
def clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, float(v)))
def normalize(value, lo, hi):
    if value is None:
        return None
    if hi <= lo:
        return 0.0
    return clamp((float(value)-lo)/(hi-lo)*100.0)
def category(score):
    for threshold, name in CATEGORIES:
        if score >= threshold:
            return name
    return "LOW OPPORTUNITY"
class ScoringEngine:
    def __init__(self, weights=None, version=WEIGHTS_VERSION):
        self.weights = dict(weights or DEFAULT_WEIGHTS)
        self.version = version
        if abs(sum(self.weights.values())-100) > 1e-6:
            raise ValueError("weights must sum to 100")
    def score(self, metrics):
        num=0.0; wsum=0.0; used={}
        for name, w in self.weights.items():
            v = metrics.get(name)
            if v is None:
                continue
            v = clamp(v); num += v*w; wsum += w; used[name]=v
        coverage = wsum/100.0
        score = (num/wsum) if wsum>0 else 0.0
        return {"score":round(score,2),"category":category(score),"coverage":round(coverage,3),"used":used,"weights_version":self.version}
