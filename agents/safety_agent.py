# Safety Agent — RugCheck report. FIXES legacy pools.add() TypeError (safe str coercion).
import time
import requests
from agents.base import BaseAgent
from brain4.models import AgentFinding, SourceMeta, DataStatus
from brain4.scoring_engine import clamp

RUG_URL = "https://api.rugcheck.xyz/v1/tokens/%s/report"
_MISSING = object()

def _f(v):
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None

def extract_pool_addresses(report):
    pools = set()
    for m in (report.get("markets") or []):
        if not isinstance(m, dict):
            continue
        for k in ("pubkey", "liquidityA", "liquidityB", "liquidityAAccount", "liquidityBAccount"):
            v = m.get(k)
            if isinstance(v, dict):
                v = v.get("address") or v.get("pubkey") or ""
            if isinstance(v, (list, tuple, set, dict)) or v is None:
                continue
            s = str(v).strip()
            if s:
                pools.add(s)
    return pools

def report_to_scores(report):
    mr = report.get("mintAuthority", _MISSING)
    fr = report.get("freezeAuthority", _MISSING)
    mint = None if mr is _MISSING else bool(mr)
    freeze = None if fr is _MISSING else bool(fr)
    pcts = []
    for h in (report.get("topHolders") or [])[:10]:
        if isinstance(h, dict):
            p = _f(h.get("pct"))
            if p is not None:
                pcts.append(p)
    top10 = sum(pcts) if pcts else None
    lps = []
    for m in (report.get("markets") or []):
        if isinstance(m, dict):
            lp = m.get("lp") or {}
            if isinstance(lp, dict):
                v = _f(lp.get("lpLockedPct"))
                if v is not None:
                    lps.append(v)
    lpmax = max(lps) if lps else None
    hd = clamp(100.0 - top10) if top10 is not None else None
    risks = report.get("risks") or []
    insider_pct = 0.0
    for h in (report.get("topHolders") or []):
        if isinstance(h, dict) and h.get("insider"):
            p = _f(h.get("pct"))
            if p is not None:
                insider_pct += p
    _names = " ".join(str(r.get("name", "")).lower() for r in risks if isinstance(r, dict))
    sellability_risk = any(k in _names for k in ("honeypot", "sell tax", "transfer tax", "cannot sell"))
    if mint is None or freeze is None:
        ts = None
    else:
        s = 100.0
        if mint:
            s -= 40
        if freeze:
            s -= 40
        s -= min(30.0, 5.0 * len(risks))
        if lpmax is not None and lpmax < 80:
            s -= 15
        if top10 is not None and top10 > 45:
            s -= 15
        ts = clamp(s)
    return {
        "mint_enabled": mint,
        "freeze_enabled": freeze,
        "top10_pct": top10,
        "lp_locked_pct": lpmax,
        "holder_distribution": hd,
        "token_safety": ts,
        "rugcheck_risk_count": len(risks),
        "insider_pct": insider_pct,
        "sellability_risk": sellability_risk,
        "pool_addresses": sorted(extract_pool_addresses(report)),
    }

class SafetyAgent(BaseAgent):
    name = "safety"
    def __init__(self, timeout=10):
        self.timeout = timeout
    def analyze(self, token_address, context):
        now = time.time()
        try:
            r = requests.get(RUG_URL % token_address, timeout=self.timeout)
            if r.status_code == 429:
                return AgentFinding(agent=self.name, status="ERROR", error="rugcheck 429 rate limit",
                    sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
            r.raise_for_status()
            report = r.json()
        except Exception as e:
            return AgentFinding(agent=self.name, status="ERROR", error="%s: %s" % (type(e).__name__, e),
                sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
        if not isinstance(report, dict):
            return AgentFinding(agent=self.name, status="INSUFFICIENT_DATA",
                warnings=["unexpected rugcheck payload"],
                sources=[SourceMeta("rugcheck", now, DataStatus.UNAVAILABLE.value, 0.0)])
        scores = report_to_scores(report)
        warnings = []
        for rk in (report.get("risks") or []):
            if isinstance(rk, dict) and rk.get("name"):
                warnings.append("rugcheck: %s" % rk["name"])
        findings = ["mint=%s freeze=%s lp_locked=%s top10=%s risks=%s" % (
            scores["mint_enabled"], scores["freeze_enabled"], scores["lp_locked_pct"],
            scores["top10_pct"], scores["rugcheck_risk_count"])]
        return AgentFinding(agent=self.name, status="OK", scores=scores, findings=findings, warnings=warnings,
            sources=[SourceMeta("rugcheck", now, DataStatus.LIVE.value, 1.0)])
