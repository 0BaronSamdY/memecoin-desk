# 30-day PAPER2 monitoring plan (pre-LIVE)

## Daily
- Run paper runner / smart scanner (V4_PAPER_EXEC=true) in isolated mode; never point at prod DB.
- python -m learning.evaluate --horizon 24 --limit 50  -> learning_report.json
- Review: new decisions, open/closed paper trades, realized/unrealized PnL, equity, maxDD.
- Check agent reliability (ERROR/INSUFFICIENT rates); note data-source outages (429/stale).

## Weekly
- python -m learning.strategylab backtest --version <candidate>  (walk-forward + overfit flag)
- Compare strategy versions; propose weight changes only via propose; approve ONLY if clean.
- Summarize: win-rate, expectancy, profit factor, false +/- counts, maxDD, gate blocks.

## Kill / pause criteria
- maxDD beyond configured tolerance; repeated critical-risk bypass attempt; data-source prolonged outage;
  unexpected execution path (any live_enabled=true) -> immediate stop & investigate.

## Records kept
- v4_decision_log.jsonl, paper2_trades.jsonl, paper2_state.json, learning_report.json, live_audit.jsonl, strategy_versions.json.
- Weekly checkpoint commit + tag; local tar backup.

## Exit to LIVE discussion
- Only after 30 clean days + READINESS LIVE gate satisfied + explicit owner approval.


## Tooling
- Daily: `sh scripts/daily_monitor.sh` (paper runner + digest) or `python -m learning.digest`.
- Weekly: `python -m learning.digest --weekly` (backtest + walk-forward + overfit flag).
- Records: monitoring/daily_log.jsonl (one row per date), monitoring/*.log.


## Autonomous training loop
- `export V4_AUTONOMY=true` then `python -m brain4.autonomy [--interval 300] [--cycles N] [--once]`.
- Loop: scan -> paper open -> refresh/TP/SL -> evaluate -> daily digest -> readiness check.
- Stop: `touch autonomy.stop` or Ctrl+C. Logs: monitoring/autonomy.log.jsonl.
- When readiness met writes live_readiness.json (READY_FOR_REVIEW). LIVE NEVER auto-enabled; requires Sprint 6B + explicit owner approval.
