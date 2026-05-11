# Hybrid Soccer Data Engineering Pipeline — Final Report (Markdown source)

> Export this file to PDF for submission (`P_<id>_<id>.pdf`) using VS Code “Markdown PDF”, pandoc, or browser print-to-PDF.

## 1. Dataset description

### 1.1 Sources

| Source | Scope | Access | Notes |
|--------|-------|--------|-------|
| [football-data.co.uk](https://www.football-data.co.uk) | Premier League (`E0`), La Liga (`SP1`), Ligue 1 (`F1`) | CSV download via `scripts/download_raw_data.py` | Includes match results, simple match stats columns, and odds fields (not all used). |
| [Kaggle UCL dataset (1955–2023)](https://www.kaggle.com/datasets/fardifaalam170041060/champions-league-dataset-1955-2023) | UEFA Champions League | Manual download + extract to `data/raw/ucl/` | Replace `ucl_sample.csv` with the real extract for production runs. |
| Synthetic stream | Live JSON events | `producers/kafka_live_simulator.py` | Allowed by the brief; emulates pass/shot/goal ticks for streaming analytics. |

### 1.2 Structure

- **Batch domestic files** share a common header pattern (`Div`, `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`, …). They land in `data/raw/leagues`.
- **UCL extracts** are normalized in Spark to the same logical columns (`league_code='UCL'`, `season_label`, `match_date`, team names, final goals).

### 1.3 Size

Record totals depend on downloaded seasons — three domestic divisions × multi-season bundles plus UCL historically guarantees ** ≫ 10,000 rows** once fully populated. Quote exact counts in your final PDF after running:

```sql
SELECT COUNT(*) FROM fact_match;
```

## 2. System architecture

The solution implements hybrid analytics:

```text
CSV (batch) --Spark--> PostgreSQL dimensional model <--Spark Streaming-- Kafka <-- simulator
PostgreSQL <--Streamlit dashboards (batch + polled streaming tables)
```

- **Batch path** focuses on fidelity, deterministic joins, and curated marts (`mart.*` views relying on analytic SQL windows).
- **Stream path** focuses on freshness: tumbling sixty-second KPI windows and a lightweight live scoreboard table updated from synthetic producer events processed by Spark Structured Streaming.

## 3. Implementation details

### Tools and versions

- Apache Spark 3.5.x (batch + Structured Streaming).
- PostgreSQL 15 (`docker-compose.yml`).
- Redpanda (Kafka API–compatible broker) exposing `localhost:19092`.
- Python 3.10+ orchestration helpers + Streamlit dashboard.
- `kafka-python`, `psycopg2`, `requests`, `pandas`.

### Modules

| Path | Responsibility |
|------|------------------|
| `docker-compose.yml` | Postgres bootstrap + Redpanda for Kafka protocol. |
| `sql/schema.sql` | Staging + dimensional tables + live tables. |
| `sql/marts/mart_window_examples.sql` | Window-function views for analytics. |
| `jobs/spark/batch_etl.py` | Spark transforms + JDBC staging + Psycopg2 merge into facts. |
| `jobs/streaming/spark_stream_consumer.py` | Spark Streaming reading Redpanda topic, writing live tables. |
| `producers/kafka_live_simulator.py` | Continuous JSON workload. |
| `dashboard/streamlit_app.py` | Lightweight Streamlit serving layer visuals. |
| `web/backend/app.py` + `web/frontend/*` | **Optional standout UI:** FastAPI JSON API (`/api/...`) + React/Vite SPA (`/ui/`) layered on Postgres marts + live telemetry tables with polished charts + realtime polling. |

### How to reproduce

Follow `README.md` (Docker infra → downloads → Spark batch → producer + Spark streaming → dashboard).

## 4. Processing logic

### 4.1 Batch logic (`batch_etl.py`)

1. Ingest CSVs via Spark unified schema union.
2. Apply competition codes (`E0`,`SP1`,`F1`,`UCL`) plus season labels inferred from filenames (domestic) or provided columns (UCL).
3. Overwrite JDBC staging snapshot `public.stg_match`.
4. Python merge upserts surrogate keys (`dim_team`, `dim_season`) and loads `fact_match` with deterministic `match_uid = SHA256(competition|date|home|away)`.
5. Run data-quality notions implicitly by rejecting null scores or unknown competitions.

### 4.2 Streaming logic (`spark_stream_consumer.py`)

1. Consume `soccer.live.events` Micro-batches parsed from Kafka `value`.
2. Insert raw echoes into `live_event_log`.
3. For `goal` events, increment `live_match_state` counters using UPSERT deltas.
4. Aggregate each micro-batch into **60‑second tumble windows**, persisting aggregates to `live_window_metrics`.

### 4.3 Data modelling

Logical entities: Competition, Season, Team, Match. Physical layout = star schema centered on `fact_match`, with bridging keys maintained through Python merge for readability.

Staging preserves raw strings for lineage; dimensional tables canonicalize aliases via `dim_team_alias` + `team_aliases.csv`.

### 4.4 Window functions (PostgreSQL mart layer)

Examples (see `/sql/marts/mart_window_examples.sql` for full SQL):

- `ROW_NUMBER()` sequences each club’s matches within a `(competition_sk, season_label)` slice—useful ordering prior to analytic windows.
- `SUM(goals_for - goals_away) OVER (PARTITION BY competition,season,team ORDER BY date ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)` expresses **five-match momentum** as a sliding operational KPI.

Interpretation Rolling windows highlight short-term imbalance vs seasonal averages surfaced in dashboard “Batch analytics • chart 3”.

## 5. Results and insights

### 5.1 Batch patterns

- Compare `avg_total_goals` and `home_win_pct` slices from `mart.v_dashboard_overview_batch` to observe structural differences among Premier League vs La Liga vs Ligue 1 competitiveness.
- Use rolling goal-balance visuals to pinpoint streaky clubs.

### 5.2 Real-time behaviour

- `live_window_metrics` reacts within seconds once producer + Spark job run; bursts align with stochastic generator weights (pass-heavy stream with occasional spikes when goals occur).
- `live_match_state` demonstrates incremental updates contrasting static `fact_match` truth after full-time.

### 5.3 Batch vs stream comparisons

| Dimension | Batch (`fact_match`) | Stream (`live_*` tables) |
|-----------|-----------------------|---------------------------|
| Latency | Post-load (minutes) | Sub-minute micro-batches |
| Correctness | Final authoritative scores | Synthetic partial state intended for demos |
| Use case | Historical reporting compliance | Incident-style monitoring / alerting PoC |

Reconciliation story: batch truth remains canonical; streaming scoreboard is **illustrative** unless fed by official match-event APIs (out of scope per synthetic allowance).

## 6. Data operations practice

- **Infrastructure-as-code:** `docker-compose.yml` pins images and mounts SQL initialization for reproducible environments.
- **CI:** `.github/workflows/ci.yml` executes `docker compose config` + `pytest` to guard compose validity and lightweight unit tests.
- **Versioned SQL:** schema + mart SQL tracked in git; `sql/migrations/README.md` documents how to extend with Flyway if desired.

---

## Appendix checklist for PDF polishing

1. Embed architecture diagram screenshot (exported from Markdown mermaid elsewhere if needed).
2. Include command transcript snippets + query outputs with timestamps.
3. Replace synthetic UCL CSV note once final Kaggle extract ingested — cite dataset license verbatim from Kaggle.
