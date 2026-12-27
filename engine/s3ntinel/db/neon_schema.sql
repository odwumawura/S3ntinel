-- =====================================================================
-- S3ntinel — Neon PostgreSQL schema (complete, idempotent)
-- =====================================================================
-- Generated 2026-12-25 to mirror NeonClient.init_schema() in neon.py
-- EXACTLY, including the Phase 1 execution-mode columns.
--
-- HOW TO RUN ("just in case" belt-and-braces):
--   Neon Console -> your project -> SQL Editor -> paste this whole
--   file -> Run. (If your editor runs one statement at a time, run
--   each CREATE / ALTER block separately — order does not matter.)
--
-- SAFETY:
--   * Every statement is CREATE ... IF NOT EXISTS /
--     ADD COLUMN IF NOT EXISTS, so this file is safe to re-run any
--     number of times. Nothing is dropped, truncated, or rewritten.
--   * The app also runs this same DDL automatically on first write,
--     so running it manually is optional insurance only.
--   * Existing rows in pre-execution-mode tables gain
--     mode/execution_mode = 'paper' from the column DEFAULT, which is
--     truthful: everything written before 2026-12-25 was simulation.
--
-- COLUMN SEMANTICS:
--   * cron_telemetry.mode          = RUN TASK (ALL/lite/copilot/...)
--   * cron_telemetry.execution_mode = paper|live (Phase 1: always paper)
--   * radar_snapshots.mode, trade_journal.mode, token_audits.mode
--                                  = paper|live execution mode
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1) Tables (fresh databases get the Phase 1 columns inline)
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS cron_telemetry (
    id SERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duration_seconds NUMERIC(6, 2) NOT NULL DEFAULT 0.0,
    status VARCHAR(32) NOT NULL DEFAULT 'HEALTHY',
    mode VARCHAR(32) NOT NULL DEFAULT 'ALL',
    execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper',
    feeds_synced INTEGER NOT NULL DEFAULT 18,
    btc_price NUMERIC(14, 2) NOT NULL DEFAULT 0.0,
    active_positions INTEGER NOT NULL DEFAULT 0,
    wallet_balance NUMERIC(14, 2) NOT NULL DEFAULT 100.0,
    summary TEXT
);

CREATE TABLE IF NOT EXISTS radar_snapshots (
    id SERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    mode VARCHAR(16) NOT NULL DEFAULT 'paper',
    btc_price NUMERIC(14, 2),
    eth_price NUMERIC(14, 2),
    sol_price NUMERIC(14, 2),
    fng_value INTEGER,
    fng_classification VARCHAR(32),
    funding_rate_pct NUMERIC(10, 6),
    ust10y_yield NUMERIC(6, 3),
    dxy_index NUMERIC(8, 3),
    macro_alignment VARCHAR(32),
    metrics_json JSONB
);

CREATE TABLE IF NOT EXISTS trade_journal (
    id SERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    mode VARCHAR(16) NOT NULL DEFAULT 'paper',
    event_type VARCHAR(64) NOT NULL,
    symbol VARCHAR(32),
    size_usd NUMERIC(14, 2),
    entry_price NUMERIC(16, 8),
    exit_price NUMERIC(16, 8),
    pnl_usd NUMERIC(14, 2),
    r_multiple NUMERIC(8, 2),
    details JSONB
);

CREATE TABLE IF NOT EXISTS token_audits (
    id SERIAL PRIMARY KEY,
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    mode VARCHAR(16) NOT NULL DEFAULT 'paper',
    address VARCHAR(128) NOT NULL,
    symbol VARCHAR(32),
    name VARCHAR(128),
    chain VARCHAR(32),
    dex_id VARCHAR(32),
    price_usd NUMERIC(20, 10),
    liquidity_usd NUMERIC(16, 2),
    volume_24h_usd NUMERIC(16, 2),
    risk_score INTEGER,
    risk_level VARCHAR(32),
    is_honeypot BOOLEAN DEFAULT FALSE,
    audit_json JSONB
);

-- ---------------------------------------------------------------------
-- Meme-token tracking registry (Telegram star/skip lifecycle; see
-- modes/sniper/tracking.py). address is the PRIMARY KEY so the app's
-- upsert can ON CONFLICT (address) DO UPDATE. state moves
-- alerted -> starred | skipped -> archived (see tracking.py).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS meme_token_tracking (
    address VARCHAR(128) PRIMARY KEY,
    state VARCHAR(16) NOT NULL DEFAULT 'alerted',
    name VARCHAR(128),
    symbol VARCHAR(32),
    chain VARCHAR(32),
    dex_id VARCHAR(32),
    pair_address VARCHAR(128),
    first_seen_price NUMERIC(20, 10),
    baseline_price NUMERIC(20, 10),
    last_price NUMERIC(20, 10),
    peak_price NUMERIC(20, 10),
    first_liquidity_usd NUMERIC(16, 2),
    last_liquidity_usd NUMERIC(16, 2),
    first_risk_score INTEGER,
    last_risk_score INTEGER,
    skip_price NUMERIC(20, 10),
    skip_liquidity_usd NUMERIC(16, 2),
    skip_risk_score INTEGER,
    alert_count INTEGER NOT NULL DEFAULT 1,
    ai_realert_count INTEGER NOT NULL DEFAULT 0,
    milestones JSONB,
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    last_alert_at TIMESTAMPTZ,
    starred_at TIMESTAMPTZ,
    skipped_at TIMESTAMPTZ,
    archived_at TIMESTAMPTZ,
    last_realert_attempt_at TIMESTAMPTZ,
    execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper',
    audit_json JSONB
);

CREATE INDEX IF NOT EXISTS idx_meme_token_tracking_state ON meme_token_tracking (state);


-- ---------------------------------------------------------------------
-- 1b) Shared engine settings (M4.1): ONE operating_mode / enabled_types
--     copy read by every deployment (Render dashboard/API + GitHub
--     Actions cloud runner). Key/value rows, last-write-wins per key.
--     Local engine_state.json remains the fallback when Neon is
--     unconfigured or unreachable. Meme approval tokens are NOT stored
--     here (minutes-lived, single-deployment by design).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS engine_settings (
    key VARCHAR(64) PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ---------------------------------------------------------------------
-- 2) Migrations for tables created BEFORE execution mode existed
--    (no-ops on fresh databases; backfill is the DEFAULT 'paper')
-- ---------------------------------------------------------------------

ALTER TABLE cron_telemetry ADD COLUMN IF NOT EXISTS execution_mode VARCHAR(16) NOT NULL DEFAULT 'paper';

ALTER TABLE radar_snapshots ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';

ALTER TABLE trade_journal ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';

ALTER TABLE token_audits ADD COLUMN IF NOT EXISTS mode VARCHAR(16) NOT NULL DEFAULT 'paper';


-- ---------------------------------------------------------------------
-- 3) Verification (safe SELECTs — run any time to sanity-check)
-- ---------------------------------------------------------------------

-- Row counts per table:
SELECT 'cron_telemetry'  AS table_name, COUNT(*) AS rows FROM cron_telemetry
UNION ALL
SELECT 'radar_snapshots' AS table_name, COUNT(*) AS rows FROM radar_snapshots
UNION ALL
SELECT 'trade_journal'   AS table_name, COUNT(*) AS rows FROM trade_journal
UNION ALL
SELECT 'token_audits'    AS table_name, COUNT(*) AS rows FROM token_audits
UNION ALL
SELECT 'meme_token_tracking', COUNT(*) FROM meme_token_tracking;

-- Execution-mode columns present with the right defaults:
SELECT table_name, column_name, data_type, column_default
FROM information_schema.columns
WHERE table_name IN ('cron_telemetry', 'radar_snapshots', 'trade_journal', 'token_audits')
  AND column_name IN ('mode', 'execution_mode')
ORDER BY table_name, column_name;

-- Modes actually stored (expect only 'paper' until a live adapter exists):
SELECT 'cron_telemetry' AS table_name, execution_mode AS mode_value, COUNT(*) AS rows
FROM cron_telemetry GROUP BY execution_mode
UNION ALL
SELECT 'trade_journal', mode, COUNT(*) FROM trade_journal GROUP BY mode
UNION ALL
SELECT 'token_audits', mode, COUNT(*) FROM token_audits GROUP BY mode
UNION ALL
SELECT 'radar_snapshots', mode, COUNT(*) FROM radar_snapshots GROUP BY mode;


-- ---------------------------------------------------------------------
-- 4) Optional spot-checks (uncomment to peek at the latest rows)
-- ---------------------------------------------------------------------

-- SELECT * FROM cron_telemetry   ORDER BY timestamp_utc DESC LIMIT 5;
-- SELECT * FROM radar_snapshots  ORDER BY timestamp_utc DESC LIMIT 5;
-- SELECT * FROM trade_journal    ORDER BY timestamp_utc DESC LIMIT 5;
-- SELECT * FROM token_audits     ORDER BY timestamp_utc DESC LIMIT 5;
