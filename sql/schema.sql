-- Physical model: staging + dimensional core + operational stream tables.

CREATE SCHEMA IF NOT EXISTS mart;

CREATE TABLE IF NOT EXISTS stg_match (
    stg_id            BIGSERIAL PRIMARY KEY,
    source_system     TEXT NOT NULL DEFAULT 'football-data',
    league_code       TEXT NOT NULL,
    match_date_raw    TEXT,
    match_ts          TIMESTAMP,
    season_label      TEXT,
    home_team_raw     TEXT NOT NULL,
    away_team_raw     TEXT NOT NULL,
    goals_home        INTEGER,
    goals_away        INTEGER,
    ingestion_ts      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT stg_goals_ck CHECK (
        goals_home IS NULL OR goals_home BETWEEN 0 AND 30
    ),
    CONSTRAINT stg_goals_ck_away CHECK (
        goals_away IS NULL OR goals_away BETWEEN 0 AND 30
    )
);

CREATE TABLE IF NOT EXISTS dim_competition (
    competition_sk SERIAL PRIMARY KEY,
    competition_code TEXT NOT NULL UNIQUE,
    display_name     TEXT NOT NULL
);

INSERT INTO dim_competition (competition_code, display_name)
VALUES
    ('E0', 'Premier League'),
    ('SP1', 'La Liga'),
    ('F1', 'Ligue 1'),
    ('UCL', 'UEFA Champions League')
ON CONFLICT (competition_code) DO NOTHING;

CREATE TABLE IF NOT EXISTS dim_team (
    team_sk          SERIAL PRIMARY KEY,
    canonical_name   TEXT NOT NULL UNIQUE,
    normalized_key   TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_team_alias (
    alias_key        TEXT PRIMARY KEY,
    canonical_name   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_season (
    season_sk SERIAL PRIMARY KEY,
    season_label TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS fact_match (
    match_sk BIGSERIAL PRIMARY KEY,
    match_uid TEXT NOT NULL UNIQUE,
    competition_sk INTEGER NOT NULL REFERENCES dim_competition(competition_sk),
    season_sk INTEGER NOT NULL REFERENCES dim_season(season_sk),
    match_date DATE NOT NULL,
    home_team_sk INTEGER NOT NULL REFERENCES dim_team(team_sk),
    away_team_sk INTEGER NOT NULL REFERENCES dim_team(team_sk),
    goals_home INTEGER NOT NULL CHECK (goals_home BETWEEN 0 AND 30),
    goals_away INTEGER NOT NULL CHECK (goals_away BETWEEN 0 AND 30),
    source_system TEXT NOT NULL DEFAULT 'blend'
);

CREATE INDEX IF NOT EXISTS idx_fact_match_comp_season_date
    ON fact_match(competition_sk, season_sk, match_date);

CREATE TABLE IF NOT EXISTS live_event_log (
    event_id BIGSERIAL PRIMARY KEY,
    ingest_ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    match_uid TEXT NOT NULL,
    simulated_minute SMALLINT NOT NULL CHECK (simulated_minute BETWEEN 0 AND 130),
    event_type TEXT NOT NULL,
    actor_team TEXT,
    meta JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS live_window_metrics (
    window_end TIMESTAMPTZ NOT NULL,
    match_uid TEXT NOT NULL,
    event_count BIGINT NOT NULL,
    goal_events BIGINT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (window_end, match_uid)
);

-- Dashboard helper: refreshed by streaming job inserts (UPSERT semantics in consumer).
CREATE TABLE IF NOT EXISTS live_match_state (
    match_uid TEXT PRIMARY KEY,
    home_goals_estimate INTEGER NOT NULL DEFAULT 0 CHECK (home_goals_estimate BETWEEN 0 AND 30),
    away_goals_estimate INTEGER NOT NULL DEFAULT 0 CHECK (away_goals_estimate BETWEEN 0 AND 30),
    last_event_ts TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
