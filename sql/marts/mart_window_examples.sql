-- Window-function marts for dashboards and report citations.

CREATE SCHEMA IF NOT EXISTS mart;

CREATE OR REPLACE VIEW mart.v_team_match_long AS
SELECT
    fm.match_sk,
    fm.match_uid,
    fm.match_date,
    dc.display_name AS competition,
    ds.season_label,
    fm.home_team_sk AS team_sk,
    ht.canonical_name AS team_name,
    fm.goals_home AS goals_for,
    fm.goals_away AS goals_against,
    CASE
        WHEN fm.goals_home > fm.goals_away THEN 'W'
        WHEN fm.goals_home < fm.goals_away THEN 'L'
        ELSE 'D'
    END AS result_code,
    hm.canonical_name AS opponent_name,
    ROW_NUMBER() OVER (
        PARTITION BY fm.home_team_sk, ds.season_label, fm.competition_sk
        ORDER BY fm.match_date, fm.match_sk
    ) AS ordinal_in_season_home
FROM public.fact_match fm
JOIN public.dim_competition dc ON dc.competition_sk = fm.competition_sk
JOIN public.dim_season ds ON ds.season_sk = fm.season_sk
JOIN public.dim_team ht ON ht.team_sk = fm.home_team_sk
JOIN public.dim_team hm ON hm.team_sk = fm.away_team_sk

UNION ALL

SELECT
    fm.match_sk,
    fm.match_uid,
    fm.match_date,
    dc.display_name,
    ds.season_label,
    fm.away_team_sk,
    ht.canonical_name,
    fm.goals_away,
    fm.goals_home,
    CASE
        WHEN fm.goals_away > fm.goals_home THEN 'W'
        WHEN fm.goals_away < fm.goals_home THEN 'L'
        ELSE 'D'
    END,
    hm.canonical_name,
    ROW_NUMBER() OVER (
        PARTITION BY fm.away_team_sk, ds.season_label, fm.competition_sk
        ORDER BY fm.match_date, fm.match_sk
    )
FROM public.fact_match fm
JOIN public.dim_competition dc ON dc.competition_sk = fm.competition_sk
JOIN public.dim_season ds ON ds.season_sk = fm.season_sk
JOIN public.dim_team ht ON ht.team_sk = fm.away_team_sk
JOIN public.dim_team hm ON hm.team_sk = fm.home_team_sk;


CREATE OR REPLACE VIEW mart.v_team_rolling_goal_balance AS
SELECT
    base.match_sk,
    base.match_uid,
    base.match_date,
    base.competition,
    base.season_label,
    base.team_sk,
    base.team_name,
    base.goals_for,
    base.goals_against,
    base.result_code,
    base.opponent_name,
    base.ordinal_in_season_home,
    SUM(base.goals_for - base.goals_against) OVER rolling AS rolling_goal_balance_5,
    AVG(base.goals_for) OVER rolling AS avg_goals_for_prev5
FROM mart.v_team_match_long AS base
WINDOW rolling AS (
    PARTITION BY base.competition, base.season_label, base.team_name
    ORDER BY base.match_date, base.match_sk
    ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
);


CREATE OR REPLACE VIEW mart.v_dashboard_overview_batch AS
SELECT
    dc.display_name AS competition,
    ds.season_label,
    COUNT(*) AS matches,
    AVG(fm.goals_home + fm.goals_away)::NUMERIC AS avg_total_goals,
    ROUND(
        (SUM(CASE WHEN fm.goals_home > fm.goals_away THEN 1 ELSE 0 END)::NUMERIC / COUNT(*)),
        4
    ) AS home_win_pct
FROM public.fact_match fm
JOIN public.dim_competition dc ON dc.competition_sk = fm.competition_sk
JOIN public.dim_season ds ON ds.season_sk = fm.season_sk
GROUP BY 1, 2
ORDER BY 1, 2;


COMMENT ON VIEW mart.v_team_match_long IS
'Long-format rows per club appearance with ROW_NUMBER partitioned by competition-season-team.';
COMMENT ON VIEW mart.v_team_rolling_goal_balance IS
'ROLLING aggregates over ROWS BETWEEN 4 PRECEDING AND CURRENT ROW (prior five contests).';


COMMENT ON VIEW mart.v_dashboard_overview_batch IS 'Batch-only aggregates powering static dashboard tiles.';
