# CLI: python -m brain4.cli <solana_token_mint> [--json]  (SHADOW mode, no execution)
import json, sys
from brain4 import runtime
from execution.paper_executor import simulate_entry, simulate_exit

def print_paper_sim(d):
    sc = {}
    for f in (d.agent_findings or []):
        if f.get("agent") == "scanner":
            sc = f.get("scores") or {}
    price = sc.get("price_usd"); liq = sc.get("liquidity_usd")
    print("--- PAPER SIM (not a real trade, not persisted) ---")
    if d.decision not in ("BUY_CANDIDATE", "STRONG_BUY_CANDIDATE") or d.risk_gate != "PASS":
        print("no simulated entry: decision=%s gate=%s" % (d.decision, d.risk_gate))
        return
    e = simulate_entry(price, liq, 50.0)
    print("entry: %s notional=$50 filled=$%s unfilled=$%s exec=%s impact=%s%% fees=$%s" % (
        e["status"], e.get("filled_notional"), e.get("unfilled_notional"),
        e.get("exec_price"), e.get("impact_pct"), e.get("fees_paid")))
    if e["status"] in ("FILLED", "PARTIAL") and price:
        x = simulate_exit(e, price * 1.1)
        print("exit @+10%%: %s pnl=$%s (%s%%)" % (
            x["status"], round(x.get("realized_pnl", 0.0), 4), round(x.get("return_pct", 0.0), 2)))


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
    if "--paper-sim" in argv:
        print_paper_sim(d)
    return 0

if __name__ == "__main__":
    sys.exit(main())
