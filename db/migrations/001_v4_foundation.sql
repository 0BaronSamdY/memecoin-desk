-- Memecoin Desk v4.0 — Sprint 1 foundation migration (ADDITIVE ONLY).
-- Creates only new v4_* tables. Never modifies existing v3.3 tables. Safe to re-run.
CREATE TABLE IF NOT EXISTS v4_strategy_versions (
    id serial PRIMARY KEY,
    version text NOT NULL UNIQUE,
    weights jsonb NOT NULL,
    thresholds jsonb,
    is_active boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS v4_decisions (
    decision_id text PRIMARY KEY,
    ts double precision NOT NULL,
    token_address text NOT NULL,
    symbol text,
    decision text NOT NULL,
    opportunity_score double precision,
    risk_score double precision,
    confidence double precision,
    risk_gate text,
    trading_mode text,
    strategy_version text,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_v4_decisions_token ON v4_decisions(token_address);
CREATE INDEX IF NOT EXISTS idx_v4_decisions_ts ON v4_decisions(ts DESC);
CREATE TABLE IF NOT EXISTS v4_agent_runs (
    id bigserial PRIMARY KEY,
    decision_id text NOT NULL REFERENCES v4_decisions(decision_id) ON DELETE CASCADE,
    agent text NOT NULL,
    status text NOT NULL,
    payload jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_v4_agent_runs_decision ON v4_agent_runs(decision_id);
