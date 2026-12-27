# Paper runner — explicit PAPER execution circuit (opt-in via V4_PAPER_EXEC).
import sys, time
from core import feature_flags as FF
from execution.paper_portfolio import PaperPortfolio

def _scanner_scores(decision):
    for f in (decision.agent_findings or []):
        if f.get("agent") == "scanner":
            return f.get("scores") or {}
    return {}

def refresh(pf):
    prices = {}
    if pf.state["positions"]:
        from agents.scanner_agent import ScannerAgent
        ag = ScannerAgent()
        for pos in list(pf.state["positions"].values()):
            f = ag.safe_run(pos["token"], {})
            p = (f.scores or {}).get("price_usd") if f.status == "OK" else None
            if p:
                prices[pos["token"]] = p
    pf.mark(prices)
    closed = pf.evaluate_exits(prices)
    eq = pf.record_equity(prices)
    return prices, closed, eq

def print_summary(pf, prices, closed, eq):
    s = pf.summary(prices)
    print("--- PAPER PORTFOLIO (mode PAPER, isolated) ---")
    print("equity=$%s cash=$%s open=%d exposure=$%s" % (s["equity"], s["cash"], s["open_positions"], s["open_exposure"]))
    print("realized=$%s unrealized=$%s maxDD=%s%%" % (s["realized_pnl"], s["unrealized_pnl"], s["max_drawdown_pct"]))
    for c in closed:
        if c.get("ok"):
            print("closed(%s): pnl=$%s (%s%%)" % (c["reason"], round(c["exit"]["realized_pnl"], 4), round(c["exit"]["return_pct"], 2)))
    for pid, pos in pf.state["positions"].items():
        print("open: %s qty=%s entry=%s last=%s tp=%s sl=%s" % (
            pos["symbol"], round(pos["qty"], 6), round(pos["entry_exec"], 8),
            round(pos.get("last_price") or 0, 8), round(pos["tp"], 8), round(pos["sl"], 8)))

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not FF.V4_PAPER_EXEC:
        print("V4_PAPER_EXEC disabled. Export V4_PAPER_EXEC=true to enable PAPER execution.")
        return 2
    pf = PaperPortfolio()
    if argv and not argv[0].startswith("--"):
        from brain4 import runtime
        mint = argv[0].strip()
        d = runtime.build_engine().analyze(mint)
        sc = _scanner_scores(d)
        res = pf.open_position(d, sc.get("price_usd"), sc.get("liquidity_usd"), price_ts=time.time())
        print("decision=%s gate=%s -> open ok=%s %s" % (d.decision, d.risk_gate, res.get("ok"), res.get("reason", "")))
    prices, closed, eq = refresh(pf)
    print_summary(pf, prices, closed, eq)
    return 0

if __name__ == "__main__":
    sys.exit(main())
