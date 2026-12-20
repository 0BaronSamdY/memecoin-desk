# Sprint 1 — Trading Brain Foundation (Phase A)

## Added (additive only, v3.3 untouched)
- core/feature_flags.py — SHADOW default; LIVE_TRADING_ENABLED hard-locked False.
- brain4/models.py — contracts: SourceMeta, AgentFinding, RiskAssessment, Decision.
- brain4/scoring_engine.py — weights v4.0.1 (20/15/20/15/10/10/10); missing data excluded, coverage reported.
- brain4/risk_gate.py — independent FAIL-CLOSED gate with veto (mint/freeze/freshness/liquidity critical).
- brain4/agent_registry.py + agents/base.py — pluggable agents, errors captured as findings.
- brain4/decision_engine.py — Opportunity/Risk/Confidence separated; Decision Log -> v4_decision_log.jsonl.
- tests/test_v4_foundation.py — 21 unit + compatibility tests.

## Key decisions
- Package named brain4 (NOT brain): a brain/ package would shadow legacy brain.py and break v3.3.
- dataclasses instead of Pydantic: pydantic-core requires Rust build on Android/Termux; zero new deps.
- Phase A does NOT write to Postgres: avoids db.py fail-counter side effects before migration exists.
- Whale activity: no verified source -> None -> INSUFFICIENT_DATA warning, never fabricated.

## Rollback
No existing file modified. Remove new dirs (core/ brain4/ agents/ tests/ docs/) or stay on main.

## Next (Phase B)
Scanner/Safety agents (incl. pools.add fix), API v4 blueprint + guarded app.py patch,
SQL migration 001_v4_foundation, Postgres decision persistence.


## Phase B1 — real data agents + CLI (app.py still untouched)
- agents/scanner_agent.py — DexScreener single-token snapshot; pair_to_scores() pure/testable.
- agents/safety_agent.py — RugCheck report; FIXES legacy pools.add() TypeError via safe str coercion;
  missing mint/freeze authority -> None -> Risk Gate FAIL-CLOSED (unknown != safe).
- brain4/cli.py — python -m brain4.cli <mint> [--json]; real analysis in SHADOW mode.
- tests/test_v4_agents.py — offline tests (pool fix, helpers, engine integration).
- price_impact not estimated yet (Liquidity Agent pending) -> warning, never fabricated.
- Next B2: API v4 blueprint + guarded app.py patch + SQL migration 001 + Postgres persistence.


## Phase B2 — API v4 blueprint (guarded app.py patch, no DB changes)
- api_v4.py — /api/v4/system/status, /brain/agents, /brain/analyze (admin+rate-limit), /brain/decisions.
- app.py — 6-line guarded registration before __main__; backup app.py.bak_b2; feature-flagged; try/except keeps v3.3 alive.
- test_v4_foundation.test_legacy_untouched now excludes app.py (controlled additive change); core trading files still untouched.
- Decisions persist to JSONL; Postgres + SQL migration deferred to Phase B3 to protect db.py fail-counter.
- Rollback: restore app.py.bak_b2 and remove api_v4.py / tests/test_v4_api.py.


## Phase B3 — additive SQL migration + isolated Postgres persistence (default OFF)
- db/migrations/001_v4_foundation.sql — ADDITIVE only (IF NOT EXISTS; v4_strategy_versions, v4_decisions, v4_agent_runs). No ALTER/DROP.
- brain4/v4_db.py — isolated Postgres writer; NEVER touches legacy db.py fail-counter; no-op unless DATABASE_URL + table + V4_DB_PERSIST.
- scripts/apply_v4_migration.py — refuses without DATABASE_URL; splits statements for psycopg2/pg8000.
- decision_engine._log — writes Postgres only when FF.V4_DB_PERSIST (default false); JSONL always.
- Rollback: drop v4_* tables (or leave; they are unused while flag off); remove v4_db.py / migration / script.


# Sprint 2 — AI Agents (8 total)
- New: Momentum, Liquidity (AMM impact ESTIMATE), Market (SOL proxy, TTL cache), Whale (honest INSUFFICIENT_DATA),
  Strategy (read-only brain.json, min sample), Portfolio (read-only paper_state.json, soft limits).
- Scanner priority=0 fills shared context; other agents reuse it -> no duplicate HTTP per token.
- brain4/runtime.py — single wiring for CLI + API (no duplicate processes).
- AgentRegistry sorts by (priority, name) and shares context dict across agents.
- Whale stays INSUFFICIENT_DATA until a verified smart-wallet source exists; no fabricated data.
- Rollback: remove new agents + runtime.py; restore api_v4.py/cli.py from git.


# Sprint 3 — Risk Intelligence
- brain4/risk_engine.py — independent extended checks + anomaly detection (insider/dev, sellability/honeypot, wash-trading vol/liq, price spikes). Fail-closed, veto.
- safety_agent now emits insider_pct + sellability_risk from RugCheck.
- decision_engine runs RiskEngine behind V4_RISK_ENGINE; anomalies -> warnings + level/gate escalation.
- /api/v4 security headers (nosniff/DENY/no-referrer). CSRF deferred to Security sprint (login flow); analyze JSON-POST already same-origin+Content-Type protected.


# Sprint 4A — Paper Execution Engine 2.0 (isolated)
- execution/paper_executor.py — fees/slippage/AMM-impact/partial fills; fail-closed on stale/missing price.
- Never touches legacy memecoin_desk.py / paper_state.json / DB.
- CLI flag --paper-sim prints a clearly-labelled SIM (not a real trade, not persisted).


# Sprint 4B — PAPER execution circuit (isolated)
- execution/paper_portfolio.py — virtual balance/positions/PnL/equity/maxDD, limits (positions/exposure/per-trade/daily-loss), TP/SL, fail-closed on stale price.
- execution/paper_runner.py — opt-in via V4_PAPER_EXEC; own state paper2_state.json / paper2_trades.jsonl (PAPER), never legacy/DB.


# Sprint 4C — Smart Scanner
- brain4/smart_scanner.py — DexScreener token-profiles discovery + watchlist fallback; pipeline scan (SHADOW); rank by opportunity.
- --paper handoff only when V4_PAPER_EXEC=true; SCAN_PAUSE rate-limit courtesy.


# Sprint 5A — Self-Learning COLLECT+EVALUATE (read-only)
- learning/outcomes.py — forward-return + WIN/FALSE_POSITIVE/FALSE_NEGATIVE/CORRECT_REJECT labeling + summary.
- learning/collector.py — join SHADOW log + PAPER trades to outcomes; agent reliability.
- learning/evaluate.py — writes learning_report.json; no strategy auto-change.


# Sprint 5B — Strategy Lab
- learning/strategy_store.py — versions (baseline v4.0.1 active); propose=candidate; approve/rollback manual only.
- learning/backtest.py — recompute opportunity under candidate weights from stored metrics_used; win_rate/PF/expectancy/maxDD; walk-forward + OVERFIT flag.
- Decision now stores metrics_used for backtest reproducibility.
- runtime uses active strategy weights (baseline = previous behavior).


# Security 1
- app.py: weak fixed secret fallback removed; ephemeral random key + warning when FLASK_SECRET_KEY unset (fail-safe, no prod outage).
- api_v4: /csrf-token + X-V4-CSRF enforcement on POST /brain/analyze; UI sends header.
- Deferred to Security-2: CSRF on legacy login/register forms (needs template changes), password-hash audit/migration of users.json.


# Security 2
- app.py: admin NOT created when ADMIN_PASSWORD missing (fail-closed, removes weak REMOVED fallback).
- CSRF on legacy login/register forms via session token + context_processor + hidden input; POST validated.
- Session cookies: HttpOnly, SameSite=Lax, Secure only when COOKIE_SECURE=true.
- Backups: *.bak_sec2. Deferred Security-3: login rate-limit, users.json hash-algorithm audit.


# API expansion (Scanner/Learning/Strategies)
- GET /scanner/tokens, POST /scanner/run (admin+csrf+cooldown)
- GET /learning/report, POST /learning/evaluate (admin+csrf)
- GET /strategies, POST /strategies/backtest|approve|rollback (admin+csrf; approve/rollback manual)


# Security 3
- Login/register POST rate-limited per IP(+username): 8/min login, 5/min register.
- Session lifetime 12h for authenticated users (before_request marks session permanent).
- v4 blueprint unhandled-exception handler returns JSON 500 without traceback; HTTPException passthrough.
- Hash audit test asserts users.json values are werkzeug hashes (skips if absent).


# Sprint 6A — Live gateway architecture (HARD-DISABLED)
- execution/live_gateway.py — preview/execute contracts, fail-closed, audit JSONL, emergency stop, idempotency, limits.
- execute ALWAYS REJECTED live_disabled; private keys never accepted; no signing/sends.
- API /live/status|preview|execute (admin+csrf). LIVE stays off until Sprint 6B + approval + 30d paper.


# Live UI tab (DISABLED)
- Live tab: DISABLED banner, status, Emergency Stop/Reset, read-only Preview (analyze->preview), Execute always REJECTED live_disabled.
- API /live/stop, /live/reset_stop (admin+csrf).
