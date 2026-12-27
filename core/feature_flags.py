# Memecoin Desk v4.0 — feature flags. Safe defaults: SHADOW, no execution.
import os
def _env_bool(name, default=False):
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")
V4_BRAIN_ENABLED = _env_bool("V4_BRAIN_ENABLED", True)
V4_SHADOW_MODE   = _env_bool("V4_SHADOW_MODE", True)
V4_API_ENABLED   = _env_bool("V4_API_ENABLED", True)
# HARD LOCK: LIVE cannot be enabled via env until Sprint 6 + separate approval.
LIVE_TRADING_ENABLED = False
TRADING_MODE = "SHADOW" if V4_SHADOW_MODE else "PAPER"

V4_DB_PERSIST = _env_bool("V4_DB_PERSIST", False)

V4_RISK_ENGINE = _env_bool("V4_RISK_ENGINE", True)

V4_PAPER_EXEC = _env_bool("V4_PAPER_EXEC", False)

V4_AUTONOMY = _env_bool("V4_AUTONOMY", False)
