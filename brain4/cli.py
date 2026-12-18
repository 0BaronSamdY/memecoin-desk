# CLI: python -m brain4.cli <solana_token_mint> [--json]  (SHADOW mode, no execution)
import json, sys
from brain4 import runtime

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0].startswith("-"):
        print("usage: python -m brain4.cli <solana_token_mint> [--json]")
        return 2
    mint = argv[0].strip()
    as_json = "--json" in argv
    d = runtime.build_engine().analyze(mint)
    if as_json:
        print(json.dumps(d.to_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        print("=== Trading Brain v4.0 [%s] ===" % d.trading_mode)
        print("Token: %s  %s" % (d.symbol or "?", d.token_address))
        print("Decision: %s" % d.decision)
        print("Opportunity: %s (%s) | Risk: %s (%s) | Confidence: %s" % (
            d.opportunity_score, d.opportunity_category, d.risk_score, d.risk_level, d.confidence))
        print("Market: %s | Data quality: %s | Freshness: %ss" % (
            d.market_condition, d.data_quality, d.data_freshness_sec))
        print("Risk Gate: %s" % d.risk_gate)
        print("Agents:")
        for f in d.agent_findings:
            print("  - %s: %s" % (f.get("agent"), f.get("status")))
        if d.warnings:
            print("Warnings:")
            for w in d.warnings[:10]:
                print("  - %s" % w)
        print("Explanation: %s" % d.explanation)
        print("Full log: v4_decision_log.jsonl (decision_id=%s)" % d.decision_id)
    return 0

if __name__ == "__main__":
    sys.exit(main())
