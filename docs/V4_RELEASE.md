# Memecoin Desk v4.0 — Release Notes
Branch: feature/trading-brain-v4-foundation (main / Render untouched).

## Modes & safety
- SHADOW by default: analyze + Decision Log, no execution.
- LIVE hard-locked: LIVE_TRADING_ENABLED=False; env cannot override. live_gateway.execute always REJECTED live_disabled.
- PAPER2 isolated: paper2_state.json / paper2_trades.jsonl; opt-in V4_PAPER_EXEC=true.
- Postgres persistence opt-in V4_DB_PERSIST + additive migration 001 (legacy db.py untouched).

## Architecture
- brain4/: models, scoring_engine (weights v4.0.1), risk_gate (fail-closed veto), risk_engine (anomalies), agent_registry, decision_engine (JSONL log + metrics_used), runtime, smart_scanner, cli.
- agents/: scanner, safety, momentum, liquidity, market, whale (honest INSUFFICIENT_DATA), strategy, portfolio.
- execution/: paper_executor (fees/slippage/AMM-impact/partial fills, fail-closed), paper_portfolio (limits/TP/SL/equity/maxDD), paper_runner, live_gateway (hard-disabled, audit, emergency stop, idempotency).
- learning/: outcomes, collector, evaluate, strategy_store (versions), backtest (walk-forward + overfit flag), strategylab (manual approve/rollback).
- api_v4.py: /system/status, /brain/*, /scanner/*, /learning/*, /strategies/*, /live/*, /csrf-token. Admin+CSRF on POST, rate limits, security headers, JSON 500 handler.
- UI: static/brain_v4.html (Neon Aurora; tabs Обзор/Анализ/Агенты/Решения/Сканер/Lab/Live); short route /brain.

## Security applied
- Weak secret fallback removed (ephemeral + warning); admin fail-closed (no REMOVED default).
- CSRF: legacy login/register forms (session token + hidden input) and v4 header X-V4-CSRF.
- Cookies HttpOnly / SameSite=Lax / Secure when COOKIE_SECURE=true; session 12h; auth rate-limit; werkzeug password hashes; hash-audit test.

## Data honesty
- Missing data => INSUFFICIENT_DATA or excluded weight (coverage), never fabricated.
- whale: no verified source => INSUFFICIENT_DATA. price_impact labelled ESTIMATE (AMM x*y=k).

## Verification
- python scripts/release_check.py  (tests + flags + source guards + git hygiene)
- python -m unittest discover -s tests

## Rollback
- Per-file backups (*.bak_sec2/sec3, brain_v4.*.bak), git tags checkpoint-*, isolated branch.
- UI: cp static/brain_v4.scroll.bak static/brain_v4.html (or later .bak variants).

## Deferred (explicit)
- Sprint 6B live signing: requires separate approval + wallet (public key only) + 30d paper + validation.
- Apply SQL migration to prod DB: optional, additive only.
- users.json hash-algorithm migration if audit ever flags plaintext.
