# PR: Memecoin Desk v4.0 — Trading Brain foundation (SHADOW), agents, risk, paper 2.0, learning, UI

## Summary
Rebuilds the decision core into an agent-based Trading Brain with independent fail-closed risk,
realistic isolated paper execution, self-learning + strategy lab, and a compact tabbed Neon Aurora UI.
LIVE trading remains hard-disabled; main/Render behavior preserved.

## Motivation
v3.3 monolithic filters + unreliable self-learning lacked separated Opportunity/Risk/Confidence,
independent risk veto, honest data-quality handling, realistic execution costs, and reproducible strategy validation.

## Changes
- brain4/ decision core + models + scoring (versioned weights) + risk gate/engine + registry + runtime + smart scanner + CLI.
- agents/ 8 agents (scanner/safety/momentum/liquidity/market/whale/strategy/portfolio); whale honest INSUFFICIENT_DATA.
- execution/ paper executor (fees/slippage/impact/partial fills), paper portfolio (limits/TP/SL/equity/maxDD), runner; live_gateway hard-disabled (audit/emergency stop/idempotency).
- learning/ outcomes+collector+evaluate; strategy_store versions; backtest walk-forward + overfit flag; manual approve/rollback.
- api_v4.py endpoints (brain/scanner/learning/strategies/live/csrf) with admin+CSRF+rate limits+security headers+JSON errors.
- UI static/brain_v4.html tabs + /brain route; backups kept.
- Security 1-3: secret fallback removed, admin fail-closed, CSRF legacy+v4, cookie hardening, auth rate-limit, session lifetime, hash audit.
- Additive SQL migration 001 (v4_* tables only); isolated v4_db writer (never touches legacy db.py fail-counter).

## Testing
- stdlib unittest suite (130+ tests) covering scoring, fail-closed gate, decision veto, agents, paper costs/limits, learning labels, backtest/walk-forward, live hard-disable, security guards, UI guards, compatibility (legacy files untouched).
- Run: python scripts/release_check.py

## Safety guarantees
- LIVE_TRADING_ENABLED=False hard lock; live execute always REJECTED live_disabled.
- No private keys accepted by live gateway; no signing/sends in this PR.
- No secrets committed (.secret_key, users.json gitignored); no fake market data presented as real.
- Legacy memecoin_desk.py / brain.py / db.py / notifier.py and templates/index.html untouched.

## Migration / compatibility
- Additive only; existing v3.3 routes/behavior unchanged. SQL migration optional & additive (IF NOT EXISTS).
- Feature flags default safe (SHADOW on, PAPER_EXEC off, DB_PERSIST off).

## Rollback
- Isolated branch + checkpoint tags + per-file backups; revert merge or restore backups.

## Reviewer checklist
- [ ] release_check.py READY
- [ ] full unittest suite OK
- [ ] /brain loads; analyze works (CSRF); Live tab shows DISABLED; execute REJECTED
- [ ] login/register still work (CSRF forms); rate-limit triggers on abuse
- [ ] no secrets in git; main untouched
