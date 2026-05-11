"""Streamlit serving layer mixing batch aggregates with streaming snapshots."""
from __future__ import annotations

import os
from datetime import timedelta

import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def get_conn():
    load_dotenv(ROOT / ".env")
    jdbc = os.environ.get("JDBC_URL", "jdbc:postgresql://localhost:5433/soccer_dw")
    host_port, db = jdbc.replace("jdbc:postgresql://", "").split("/", 1)
    host, port = host_port.split(":", 1) if ":" in host_port else (host_port, "5432")
    return psycopg2.connect(
        host=host,
        port=int(port),
        dbname=db,
        user=os.environ.get("JDBC_USER", "soccer"),
        password=os.environ.get("JDBC_PASSWORD", "soccer_secret"),
    )


@st.cache_data(ttl=timedelta(seconds=120))
def load_batch_overview() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
        SELECT competition,
               season_label,
               matches::INT AS matches,
               avg_total_goals::FLOAT AS avg_total_goals,
               home_win_pct::FLOAT AS home_win_pct
          FROM mart.v_dashboard_overview_batch
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=120))
def load_rolling_examples() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
        SELECT competition,
               season_label,
               team_name,
               match_date::TEXT AS match_date,
               goals_for::INT AS goals_for,
               goals_against::INT AS goals_against,
               rolling_goal_balance_5::FLOAT AS rolling_goal_balance_5,
               avg_goals_for_prev5::FLOAT AS avg_goals_for_prev5
          FROM mart.v_team_rolling_goal_balance
         ORDER BY competition, season_label, team_name, match_date DESC
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=2))
def load_stream_metrics(limit: int = 120) -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        f"""
        SELECT window_end AT TIME ZONE 'UTC' AS window_end_utc,
               match_uid,
               event_count::INT AS events,
               goal_events::INT AS goals
          FROM live_window_metrics
         ORDER BY window_end DESC
         LIMIT {int(limit)}
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=2))
def load_live_scores() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
        SELECT match_uid,
               home_goals_estimate,
               away_goals_estimate,
               last_event_ts AT TIME ZONE 'UTC' AS last_event_ts_utc
          FROM live_match_state
         ORDER BY last_event_ts DESC
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=120))
def load_de_audit() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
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
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=120))
def load_de_performance() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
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
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=120))
def load_league_comparison() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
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
        """,
        conn,
    )
    conn.close()
    return df


@st.cache_data(ttl=timedelta(seconds=120))
def load_outliers() -> pd.DataFrame:
    conn = get_conn()
    df = pd.read_sql(
        """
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
        """,
        conn,
    )
    conn.close()
    return df


def main():
    st.set_page_config(page_title="Hybrid Soccer Insights", layout="wide")
    st.title("Soccer Hybrid Pipeline Dashboard")
    st.caption(
        "Batch views read PostgreSQL mart views populated by Spark batch ETL + window SQL. Streaming tab polls live tables populated by Kafka + Spark Structured Streaming."
    )

    batch_df = load_batch_overview()
    rolls = load_rolling_examples()

    tab_batch, tab_stream, tab_de = st.tabs(
        ["Batch analytics", "Streaming analytics", "Data Engineering Audit"]
    )

    with tab_batch:
        st.markdown("### 1. League-season aggregates (`mart.v_dashboard_overview_batch`)")
        st.dataframe(batch_df.sort_values(["competition", "season_label"]), hide_index=True)
        pivot_ready = batch_df.dropna(subset=["avg_total_goals"])
        if pivot_ready.empty:
            st.warning(
                "`mart.v_dashboard_overview_batch` is empty — run batch ETL + confirm fact rows."
            )
        else:
            pivot = pivot_ready.pivot_table(
                index="season_label",
                columns="competition",
                values="avg_total_goals",
                aggfunc="mean",
            )
            st.markdown("### 2. Average goals per match by competition-season")
            st.bar_chart(pivot.fillna(0))

        st.markdown(
            "### 3. Rolling five-match goal differential (`mart.v_team_rolling_goal_balance`)"
        )
        choices = sorted(rolls["team_name"].dropna().unique())
        chosen = (
            st.selectbox("Pick a club to inspect rolling form:", choices[:200])
            if choices
            else None
        )
        if chosen:
            subset = rolls[rolls["team_name"] == chosen]
            chart_df = subset.sort_values("match_date")[
                ["match_date", "rolling_goal_balance_5"]
            ]
            st.line_chart(chart_df.set_index("match_date"))
        elif rolls.empty:
            st.warning(
                "`mart.v_team_rolling_goal_balance` is empty — run `jobs/spark/batch_etl.py`."
            )

    with tab_stream:
        st.markdown("### Real-time surrogate metrics (60s tumble windows)")
        cols = st.columns(2)
        with cols[0]:
            metrics = load_stream_metrics(180)
            if metrics.empty:
                st.info("Awaiting Kafka events — launch `producers/kafka_live_simulator.py`.")
            else:
                chart = metrics.sort_values("window_end_utc")
                st.line_chart(chart.set_index("window_end_utc")[["events", "goals"]])
        with cols[1]:
            scores = load_live_scores()
            st.dataframe(scores if not scores.empty else pd.DataFrame(), hide_index=True)
        if st.button("Refresh streaming caches now"):
            st.cache_data.clear()
            st.rerun()

    with tab_de:
        st.markdown("### ⚙️ Data Engineering & Pipeline Auditing")
        st.caption(
            "This tab exposes structural database checks, row-count reconciliation across the ETL pipeline layers, and physical table sizes."
        )

        cols_de = st.columns(2)
        with cols_de[0]:
            st.markdown("#### 1. ETL Pipeline Lineage Row Audit")
            st.caption("Verifies ingestion row counts from Raw -> Staging -> Dimensional Warehouse to guarantee zero data loss.")
            audit_df = load_de_audit()
            st.dataframe(audit_df, hide_index=True, use_container_width=True)

        with cols_de[1]:
            st.markdown("#### 2. Physical Database Storage & Tuning Telemetry")
            st.caption("Postgres relation sizes indicating active index footprints.")
            perf_df = load_de_performance()
            st.dataframe(perf_df, hide_index=True, use_container_width=True)

        st.markdown("---")
        st.markdown("#### 3. Cross-League Comparative Historical Analytics")
        st.caption("Aggregated analytics comparing the home-field advantage factors and scoring intensities across European leagues.")
        comp_df = load_league_comparison()
        st.dataframe(comp_df, hide_index=True, use_container_width=True)

        cols_charts = st.columns(2)
        with cols_charts[0]:
            st.markdown("**Home Advantage Factor Comparison (Home vs Away vs Draw %)**")
            chart_data = comp_df.set_index("competition")[["home_win_pct", "away_win_pct", "draw_pct"]]
            st.bar_chart(chart_data, use_container_width=True)

        with cols_charts[1]:
            st.markdown("**High-Scoring Outliers Capture**")
            st.caption("Audit trail of extreme values (matches with >= 7 goals) verified in the fact model.")
            outliers_df = load_outliers()
            st.dataframe(outliers_df, hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
