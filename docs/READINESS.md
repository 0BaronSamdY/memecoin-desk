# v4.0 Readiness & LIVE activation gate

## v4.0 acceptance (this branch)
- [ ] scripts/release_check.py => READY
- [ ] unittest suite OK
- [ ] SHADOW default; LIVE hard-locked; PAPER_EXEC/DB_PERSIST off by default
- [ ] /brain UI: tabs work; analyze returns real decision; Live tab DISABLED; execute REJECTED
- [ ] login/register work with CSRF; auth rate-limit active
- [ ] no secrets tracked; legacy core + index.html untouched
- [ ] docs + PR body present; checkpoint tag pushed

## LIVE activation gate (Sprint 6B — NOT in this PR)
- [ ] >= 30 days continuous PAPER2 with logged trades & equity curve
- [ ] learning report: stable win-rate / expectancy; false-positive rate acceptable; walk-forward clean (no overfit)
- [ ] risk gate: zero critical bypasses; emergency stop tested
- [ ] wallet: public key only; signing external; private keys never in Brain/DB
- [ ] explicit written owner approval; per-tx manual confirmation; notional/daily-loss limits set
- [ ] audit log complete; duplicate-order protection verified
- [ ] rollback + kill-switch rehearsed
