# Decision Engine — aggregates findings, computes Opportunity/Risk/Confidence,
# enforces Risk Gate veto, writes Decision Log (JSONL in Phase A; Postgres in Phase B).
# SHADOW MODE: never hands a signal to execution (Sprint 1).
import json, os, time
from brain4.models import Decision, DecisionStatus, MarketCondition, SourceMeta
from brain4.scoring_engine import ScoringEngine, MIN_COVERAGE, normalize
from brain4.risk_gate import RiskGate
from core import feature_flags as FF
STRATEGY_VERSION="shadow-v4.0.1"
LOG_PATH=os.environ.get("V4_DECISION_LOG","v4_decision_log.jsonl")
class DecisionEngine:
    def __init__(self, registry, scoring=None, gate=None, log_path=LOG_PATH):
        self.registry=registry; self.scoring=scoring or ScoringEngine(); self.gate=gate or RiskGate(); self.log_path=log_path; self.veto=None
    def _metrics(self, findings):
        m={k:None for k in self.scoring.weights}; s={}
        for f in findings:
            s.update(f.scores or {})
        m["momentum"]=s.get("momentum")
        m["volume"]=normalize(s.get("volume_24h_usd"),0,50000)
        m["liquidity"]=normalize(s.get("liquidity_usd"),0,100000)
        m["market_trend"]=s.get("market_trend")
        m["holder_distribution"]=s.get("holder_distribution")
        m["whale_activity"]=s.get("whale_activity")
        m["token_safety"]=s.get("token_safety")
        return m,s
    def analyze(self, token_address):
        findings=self.registry.run_all(token_address, {})
        sources=[]
        for f in findings:
            for src in f.sources:
                sources.append(src if isinstance(src,SourceMeta) else SourceMeta(**src))
        metrics,raw=self._metrics(findings)
        opp=self.scoring.score(metrics)
        market={"liquidity_usd":raw.get("liquidity_usd"),"price_impact_pct":raw.get("price_impact_pct")}
        risk=self.gate.assess(raw,market,sources)
        _re_extra=[]
        if FF.V4_RISK_ENGINE:
            try:
                from brain4.risk_engine import RiskEngine
                _rep=RiskEngine().evaluate(raw,market,sources)
                for _a in _rep.get("anomalies",[]):
                    _re_extra.append("anomaly: "+_a)
                if _rep.get("gate")=="BLOCK" and risk.gate=="PASS":
                    risk.gate="BLOCK"
                if _rep.get("gate")=="INSUFFICIENT_DATA" and risk.gate=="PASS":
                    risk.gate="INSUFFICIENT_DATA"
                _ord={"LOW":0,"MEDIUM":1,"HIGH":2,"CRITICAL":3}
                if _ord.get(_rep.get("level"),0)>_ord.get(risk.level,0):
                    risk.level=_rep["level"]
                if _rep.get("score",0)>risk.score:
                    risk.score=_rep["score"]
                risk.blockers=list(set(list(risk.blockers)+list(_rep.get("blockers",[]))))
            except Exception:
                _re_extra=[]
        fresh=[s for s in sources if s.is_fresh(self.gate.c["max_age"])]
        quality=(sum(s.quality for s in fresh)/len(fresh)) if fresh else 0.0
        age=max((s.age_sec() for s in sources),default=0.0)
        errors=[f for f in findings if f.status=="ERROR"]
        confidence=round(max(0.0,min(1.0,opp["coverage"]*(0.5+0.5*quality)*(1.0-0.15*len(errors)))),3)
        if risk.gate=="INSUFFICIENT_DATA" or opp["coverage"]<MIN_COVERAGE:
            status=DecisionStatus.INSUFFICIENT.value
        elif risk.gate=="BLOCK":
            status=DecisionStatus.REJECT.value
        elif opp["score"]>=75 and risk.level=="LOW" and confidence>=0.6:
            status=DecisionStatus.STRONG_BUY.value
        elif opp["score"]>=60 and risk.level in ("LOW","MEDIUM") and confidence>=0.45:
            status=DecisionStatus.BUY.value
        elif opp["score"]>=40:
            status=DecisionStatus.WATCH.value
        else:
            status=DecisionStatus.REJECT.value
        warns=[w for f in findings for w in f.warnings]+_re_extra
        if errors:
            warns+=["agent_error:%s:%s"%(f.agent,f.error) for f in errors]
        if raw.get("whale_activity") is None:
            warns.append("whale_activity: INSUFFICIENT_DATA (no verified source)")
        warns = list(dict.fromkeys(warns))
        parts=["Opportunity %s (%s), coverage %d%%."%(opp["score"],opp["category"],int(opp["coverage"]*100)),
               "Risk %s (%s), gate=%s."%(risk.score,risk.level,risk.gate)]
        if risk.blockers:
            parts.append("Blockers: "+", ".join(risk.blockers)+".")
        parts.append("Confidence %s."%confidence)
        parts.append("Final: %s. Mode %s — signal NOT executed."%(status,FF.TRADING_MODE))
        d=Decision(token_address=token_address,symbol=raw.get("symbol",""),
            opportunity_score=opp["score"],opportunity_category=opp["category"],
            risk_score=risk.score,risk_level=risk.level,confidence=confidence,
            market_condition=raw.get("market_condition",MarketCondition.UNKNOWN.value),
            decision=status,explanation=" ".join(parts),
            agent_findings=[f.to_dict() for f in findings],warnings=warns,
            data_quality=round(quality,3),data_freshness_sec=round(age,1),
            risk_gate=risk.gate,strategy_version=STRATEGY_VERSION,
            weights_version=opp["weights_version"],trading_mode=FF.TRADING_MODE,metrics_used=metrics)
        why=self.veto(d) if self.veto else None
        if why:
            d.risk_gate="BLOCK"; d.decision=DecisionStatus.REJECT.value
            d.warnings=list(d.warnings)+["veto: "+why]
        self._log(d)
        return d
    def _log(self, d):
        try:
            with open(self.log_path,"a",encoding="utf-8") as fh:
                fh.write(json.dumps(d.to_dict(),ensure_ascii=False,default=str)+chr(10))
        except Exception:
            pass
        if FF.V4_DB_PERSIST:
            try:
                from brain4 import v4_db
                v4_db.save_decision(d)
            except Exception:
                pass
