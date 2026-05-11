"""FastAPI layer: Postgres-backed JSON API + optional built SPA artifacts."""
from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .database import fetch_all

ROOT = Path(__file__).resolve().parents[2]
DIST_DIR = (ROOT / "web" / "frontend" / "dist").resolve()

load_dotenv(ROOT / ".env")

app = FastAPI(
    title="Soccer Hybrid API",
    version="1.0.0",
    description="Custom serving tier over the dimensional warehouse & streaming tables.",
)

cors_origins_env = os.environ.get("WEB_CORS_ORIGINS", "").strip()
default_origins = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
_origins_extra = (
    [o.strip() for o in cors_origins_env.split(",") if o.strip()]
    if cors_origins_env
    else []
)

# SPA dev-server / demo hosts (include common API ports for same-origin previews).
_HTTP_ORIGINS_INCS = ["http://127.0.0.1:8080", "http://localhost:8080"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(
        dict.fromkeys(_HTTP_ORIGINS_INCS + _origins_extra + default_origins)
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(psycopg2.Error)
async def database_exception_handler(request: Request, exc: psycopg2.Error):
    """Prevent opaque 500 HTML when Postgres is down or schemas are missing."""
    code = (
        503 if isinstance(exc, (psycopg2.OperationalError, psycopg2.InterfaceError)) else 500
    )
    hint = ""
    msg = str(exc).strip()
    if isinstance(exc, psycopg2.OperationalError) and "Connection refused" in msg:
        hint = (
            "PostgreSQL is not reachable — from the repo root run `docker compose up -d` "
            "(default port mapping 5433). Verify `.env` matches `JDBC_URL` / credentials."
        )
    elif isinstance(exc, psycopg2.ProgrammingError) and "does not exist" in msg.lower():
        hint = (
            "Database object missing — recreate containers (or delete the Postgres volume "
            "if you changed init SQL) then rerun compose so `schema.sql` + `mart` views load."
        )
    payload = {"detail": msg, "type": exc.__class__.__name__}
    if hint:
        payload["hint"] = hint
    return JSONResponse(status_code=code, content=payload)


def _json_safe(val):
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return float(val)
    return val


def _serialize(rows: list[dict]) -> list[dict]:
    serialized = []
    for row in rows:
        serialized.append(
            {
                k: _json_safe(v) if isinstance(v, (datetime, date, Decimal)) else v
                for k, v in row.items()
            }
        )
    return serialized


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/api/health/db")
def health_db():
    """Lightweight DB probe for operators / UI smoke tests."""
    rows = fetch_all("SELECT current_database() AS db, version() AS version")
    return rows[0] if rows else {}


@app.get("/api/batch/overview")
def batch_overview():
    sql = """
    SELECT competition,
           season_label,
           matches::BIGINT AS matches,
           avg_total_goals::FLOAT AS avg_total_goals,
           home_win_pct::FLOAT AS home_win_pct
      FROM mart.v_dashboard_overview_batch
  ORDER BY competition, season_label
    """
    return _serialize(fetch_all(sql))


@app.get("/api/batch/teams")
def batch_teams(limit: int = Query(400, ge=1, le=2000)):
    sql = """
    SELECT DISTINCT team_name AS name
      FROM mart.v_team_rolling_goal_balance
  ORDER BY 1
    LIMIT %(limit)s
    """
    return _serialize(fetch_all(sql, {"limit": limit}))


@app.get("/api/batch/rolling")
def batch_rolling(
    team: str = Query(..., min_length=2),
    limit: int = Query(140, ge=10, le=900),
):
    sql = """
    SELECT competition,
           season_label,
           team_name,
           match_date::TEXT AS match_date,
           goals_for::INT AS goals_for,
           goals_against::INT AS goals_against,
           rolling_goal_balance_5::FLOAT AS rolling_goal_balance_5,
           avg_goals_for_prev5::FLOAT AS avg_goals_for_prev5
      FROM mart.v_team_rolling_goal_balance
     WHERE team_name = %(team)s
  ORDER BY match_date ASC, competition ASC
     LIMIT %(limit)s
    """
    rows = fetch_all(sql, {"team": team, "limit": limit})
    return _serialize(rows)


@app.get("/api/stream/metrics")
def stream_metrics(limit: int = Query(480, ge=10, le=4000)):
    sql = """
    SELECT window_end AT TIME ZONE 'UTC' AS window_end,
           COALESCE(home.canonical_name || ' vs ' || away.canonical_name, m.match_uid) AS match_uid,
           event_count::BIGINT AS event_count,
           goal_events::BIGINT AS goal_events,
           updated_at AT TIME ZONE 'UTC' AS updated_at
      FROM public.live_window_metrics m
      LEFT JOIN public.fact_match fm ON fm.match_uid = m.match_uid
      LEFT JOIN public.dim_team home ON home.team_sk = fm.home_team_sk
      LEFT JOIN public.dim_team away ON away.team_sk = fm.away_team_sk
  ORDER BY window_end DESC
     LIMIT %(limit)s
    """
    return _serialize(fetch_all(sql, {"limit": limit}))


@app.get("/api/stream/scores")
def stream_scores(limit: int = Query(120, ge=5, le=900)):
    sql = """
    SELECT COALESCE(home.canonical_name || ' vs ' || away.canonical_name, l.match_uid) AS match_uid,
           l.home_goals_estimate::INT AS home_goals_estimate,
           l.away_goals_estimate::INT AS away_goals_estimate,
           l.last_event_ts AT TIME ZONE 'UTC' AS last_event_ts
      FROM public.live_match_state l
      LEFT JOIN public.fact_match fm ON fm.match_uid = l.match_uid
      LEFT JOIN public.dim_team home ON home.team_sk = fm.home_team_sk
      LEFT JOIN public.dim_team away ON away.team_sk = fm.away_team_sk
  ORDER BY l.last_event_ts DESC
     LIMIT %(limit)s
    """
    return _serialize(fetch_all(sql, {"limit": limit}))

@app.get("/api/de/pipeline-audit")
def pipeline_audit():
    """Queries row counts across staging, core dimension, and fact tables, and streaming tables."""
    sql = """
    SELECT 'stg_match' AS table_name, COUNT(*)::BIGINT AS row_count, 'Staging' AS layer FROM public.stg_match
    UNION ALL
    SELECT 'fact_match' AS table_name, COUNT(*)::BIGINT AS row_count, 'Core Fact' AS layer FROM public.fact_match
    UNION ALL
    SELECT 'dim_team' AS table_name, COUNT(*)::BIGINT AS row_count, 'Dimension' AS layer FROM public.dim_team
    UNION ALL
    SELECT 'dim_season' AS table_name, COUNT(*)::BIGINT AS row_count, 'Dimension' AS layer FROM public.dim_season
    UNION ALL
    SELECT 'dim_competition' AS table_name, COUNT(*)::BIGINT AS row_count, 'Dimension' AS layer FROM public.dim_competition
    UNION ALL
    SELECT 'live_event_log' AS table_name, COUNT(*)::BIGINT AS row_count, 'Streaming' AS layer FROM public.live_event_log
    UNION ALL
    SELECT 'live_window_metrics' AS table_name, COUNT(*)::BIGINT AS row_count, 'Streaming' AS layer FROM public.live_window_metrics
    UNION ALL
    SELECT 'live_match_state' AS table_name, COUNT(*)::BIGINT AS row_count, 'Streaming' AS layer FROM public.live_match_state
    ORDER BY layer, table_name;
    """
    return _serialize(fetch_all(sql))


@app.get("/api/de/db-performance")
def db_performance():
    """Queries physical sizes of tables and indexes from PostgreSQL catalogs."""
    sql = """
    SELECT
        relname AS table_name,
        pg_size_pretty(pg_total_relation_size(C.oid)) AS total_size,
        pg_size_pretty(pg_relation_size(C.oid)) AS table_size,
        pg_size_pretty(pg_total_relation_size(C.oid) - pg_relation_size(C.oid)) AS index_size,
        (SELECT count(*) FROM pg_index WHERE indrelid = C.oid)::INT AS index_count
    FROM pg_class C
    LEFT JOIN pg_namespace N ON (N.oid = C.relnamespace)
    WHERE nspname = 'public' AND relkind = 'r'
    ORDER BY pg_total_relation_size(C.oid) DESC;
    """
    return _serialize(fetch_all(sql))


@app.get("/api/de/league-comparison")
def league_comparison():
    """Computes advanced metrics comparing domestic leagues (matches, avg goals, home win pct, home advantage factor)."""
    sql = """
    SELECT
        dc.display_name AS competition,
        COUNT(*)::INT AS total_matches,
        ROUND(AVG(fm.goals_home + fm.goals_away)::NUMERIC, 2)::FLOAT AS avg_goals,
        ROUND((SUM(CASE WHEN fm.goals_home > fm.goals_away THEN 1 ELSE 0 END)::NUMERIC / COUNT(*)) * 100, 1)::FLOAT AS home_win_pct,
        ROUND((SUM(CASE WHEN fm.goals_away > fm.goals_home THEN 1 ELSE 0 END)::NUMERIC / COUNT(*)) * 100, 1)::FLOAT AS away_win_pct,
        ROUND((SUM(CASE WHEN fm.goals_home = fm.goals_away THEN 1 ELSE 0 END)::NUMERIC / COUNT(*)) * 100, 1)::FLOAT AS draw_pct,
        ROUND((AVG(fm.goals_home) - AVG(fm.goals_away))::NUMERIC, 2)::FLOAT AS home_advantage_margin
    FROM public.fact_match fm
    JOIN public.dim_competition dc ON dc.competition_sk = fm.competition_sk
    GROUP BY dc.display_name
    ORDER BY avg_goals DESC;
    """
    return _serialize(fetch_all(sql))


@app.get("/api/de/outliers")
def outliers():
    """Retrieves the top highest-scoring historical matches in the system (outliers)."""
    sql = """
    SELECT
        fm.match_date::TEXT AS match_date,
        dc.display_name AS competition,
        ds.season_label AS season,
        ht.canonical_name AS home_team,
        at.canonical_name AS away_team,
        fm.goals_home,
        fm.goals_away,
        (fm.goals_home + fm.goals_away) AS total_goals
    FROM public.fact_match fm
    JOIN public.dim_competition dc ON dc.competition_sk = fm.competition_sk
    JOIN public.dim_season ds ON ds.season_sk = fm.season_sk
    JOIN public.dim_team ht ON ht.team_sk = fm.home_team_sk
    JOIN public.dim_team at ON at.team_sk = fm.away_team_sk
    WHERE (fm.goals_home + fm.goals_away) >= 7
    ORDER BY total_goals DESC, fm.match_date DESC
    LIMIT 20;
    """
    return _serialize(fetch_all(sql))


index_file = DIST_DIR / "index.html"
if index_file.exists():
    app.mount(
        "/ui",
        StaticFiles(directory=DIST_DIR, html=True),
        name="spa-console",
    )


@app.get("/")
def root():
    if index_file.exists():
        return RedirectResponse(url="/ui/")
    return {
        "message": "API ready. Start the React dev server (`cd web/frontend && npm install && npm run dev`) or build the bundle (`npm run build`) and revisit http://localhost:8000/",
        "openapi": "/openapi.json",
        "docs": "/docs",
    }
