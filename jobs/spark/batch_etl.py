"""Spark batch ingestion: leagues + UCL-style CSVs -> PostgreSQL."""
from __future__ import annotations

import csv
import hashlib
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType, StringType, TimestampType

ROOT = Path(__file__).resolve().parents[2]
LEAGUES_DIR = ROOT / "data" / "raw" / "leagues"
UCL_DIR = ROOT / "data" / "raw" / "ucl"
ALIAS_PATH = ROOT / "config" / "team_aliases.csv"


def normalize_season_segment(folder_code: str) -> str:
    yy_a = int(folder_code[:2])
    yy_b = int(folder_code[2:])
    start = f"{2000 + yy_a:04d}"
    end_short = f"{(2000 + yy_b) % 100:02d}"
    return f"{start[:4]}-{end_short}"


def load_alias_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    if ALIAS_PATH.exists():
        with ALIAS_PATH.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                mapping[_normalize(row["alias"])] = row["canonical"].strip()
    return mapping


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def resolve_team(name: str, aliases: dict[str, str]) -> str:
    return aliases.get(_normalize(name), name.strip())


def match_uid(league_code: str, match_date, home: str, away: str) -> str:
    if hasattr(match_date, "isoformat"):
        md = match_date.isoformat()
    else:
        md = str(match_date)
    blob = "|".join([league_code, md, _normalize(home), _normalize(away)]).encode()
    return hashlib.sha256(blob).hexdigest()


def jdbc_env() -> tuple[str, dict[str, str]]:
    load_dotenv(ROOT / ".env")
    url = os.environ.get("JDBC_URL", "jdbc:postgresql://localhost:5433/soccer_dw")
    user = os.environ.get("JDBC_USER", "soccer")
    password = os.environ.get("JDBC_PASSWORD", "soccer_secret")
    props = {"user": user, "password": password, "driver": "org.postgresql.Driver"}
    return url, props


def parse_jdbc(url: str, user: str, password: str):
    body = url.replace("jdbc:postgresql://", "")
    host_port, dbname = body.split("/", 1)
    host, port = (
        host_port.split(":", 1) if ":" in host_port else (host_port, "5432")
    )
    return host, int(port), dbname, user, password


def read_league_frames(spark: SparkSession):
    frames = []
    if not LEAGUES_DIR.exists():
        return frames
    for file in sorted(LEAGUES_DIR.glob("*.csv")):
        parts = file.name.split("_")
        if len(parts) < 2:
            continue
        season_code, div = parts[0], parts[1]
        season_label = normalize_season_segment(season_code)
        raw = (
            spark.read.option("header", True)
            .option("encoding", "UTF-8")
            .csv(str(file))
        )
        formatted = (
            raw.select(
                F.col("Div").alias("league_code"),
                F.col("Date").alias("match_date_raw"),
                F.to_timestamp(F.col("Date"), "dd/MM/yyyy").alias("match_ts"),
                F.lit(season_label).alias("season_label"),
                F.col("HomeTeam").alias("home_team_raw"),
                F.col("AwayTeam").alias("away_team_raw"),
                F.col("FTHG").cast(IntegerType()).alias("goals_home"),
                F.col("FTAG").cast(IntegerType()).alias("goals_away"),
                F.lit("football-data").alias("source_system"),
            )
            .filter(F.col("league_code").isin("E0", "SP1", "F1"))
        )
        frames.append(formatted)
    return frames


def read_ucl_frames(spark: SparkSession):
    frames = []
    if not UCL_DIR.exists():
        return frames
    for file in sorted(UCL_DIR.glob("*.csv")):
        raw = spark.read.option("header", True).csv(str(file))
        lowered = {c.lower(): c for c in raw.columns}

        def pick(options: list[str]) -> str | None:
            for opt in options:
                if opt.lower() in lowered:
                    return lowered[opt.lower()]
                if opt in raw.columns:
                    return opt
            return None

        season_col = pick(["season_label", "season"])
        date_col = pick(["match_date", "date"])
        home_col = pick(["home_team", "home"])
        away_col = pick(["away_team", "away"])
        gh_col = pick(["goals_home", "fthg"])
        ga_col = pick(["goals_away", "ftag"])
        if not all([season_col, date_col, home_col, away_col, gh_col, ga_col]):
            continue

        frames.append(
            raw.select(
                F.lit("UCL").alias("league_code"),
                F.col(date_col).alias("match_date_raw"),
                F.coalesce(
                    F.to_timestamp(F.col(date_col), "yyyy-MM-dd"),
                    F.to_timestamp(F.col(date_col)),
                ).alias("match_ts"),
                F.col(season_col).alias("season_label"),
                F.col(home_col).alias("home_team_raw"),
                F.col(away_col).alias("away_team_raw"),
                F.col(gh_col).cast(IntegerType()),
                F.col(ga_col).cast(IntegerType()),
                F.lit("ucl_kaggle_like").alias("source_system"),
            )
        )
    return frames


def persist_staging(union, jdbc_url: str, props: dict[str, str]) -> None:
    (
        union.select(
            F.col("league_code"),
            F.col("match_date_raw").cast(StringType()),
            F.col("match_ts"),
            F.col("season_label"),
            F.col("home_team_raw"),
            F.col("away_team_raw"),
            F.col("goals_home"),
            F.col("goals_away"),
            F.col("source_system"),
        )
        .write.format("jdbc")
        .mode("overwrite")
        .option("truncate", True)
        .option("batchsize", "5000")
        .option("dbtable", "public.stg_match")
        .option("url", jdbc_url)
        .options(**props)
        .save()
    )


def upsert_core(rows: list, jdbc_url: str, user: str, password: str) -> None:
    host, port, dbname, user, password = parse_jdbc(jdbc_url, user, password)

    aliases = load_alias_map()
    enriched = []
    for r in rows:
        if r["goals_home"] is None or r["goals_away"] is None:
            continue
        league = r["league_code"]
        if league is None:
            continue
        enriched.append(
            {
                "league_code": league,
                "season_label": r["season_label"],
                "match_date": r["match_ts"].date() if r["match_ts"] else None,
                "home_team": resolve_team(r["home_team_raw"], aliases),
                "away_team": resolve_team(r["away_team_raw"], aliases),
                "goals_home": int(r["goals_home"]),
                "goals_away": int(r["goals_away"]),
                "source_system": r["source_system"],
            }
        )

    if not enriched:
        raise RuntimeError("No valid rows after cleansing — check CSV inputs.")

    conn = psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)
    conn.autocommit = True
    cur = conn.cursor()

    cur.execute("TRUNCATE TABLE public.fact_match RESTART IDENTITY CASCADE;")
    cur.execute("TRUNCATE TABLE public.dim_season RESTART IDENTITY CASCADE;")
    cur.execute("TRUNCATE TABLE public.dim_team RESTART IDENTITY CASCADE;")
    cur.execute("TRUNCATE TABLE public.dim_team_alias RESTART IDENTITY;")

    # reload alias table
    if ALIAS_PATH.exists():
        with ALIAS_PATH.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                cur.execute(
                    """
                    INSERT INTO public.dim_team_alias(alias_key, canonical_name)
                    VALUES (%s,%s)
                    ON CONFLICT (alias_key) DO NOTHING
                    """,
                    (_normalize(row["alias"]), row["canonical"].strip()),
                )

    team_names = sorted({r["home_team"] for r in enriched} | {r["away_team"] for r in enriched})
    for name in team_names:
        cur.execute(
            """
            INSERT INTO public.dim_team(canonical_name, normalized_key)
            VALUES (%s,%s)
            ON CONFLICT (canonical_name) DO NOTHING
            """,
            (name, _normalize(name)),
        )

    seasons = sorted({r["season_label"] for r in enriched if r["season_label"]})
    for season in seasons:
        cur.execute(
            """
            INSERT INTO public.dim_season(season_label)
            VALUES (%s)
            ON CONFLICT (season_label) DO NOTHING
            """,
            (season,),
        )

    cur.execute("SELECT competition_sk, competition_code FROM public.dim_competition")
    comp_map = {code: sk for sk, code in cur.fetchall()}
    cur.execute("SELECT season_sk, season_label FROM public.dim_season")
    season_map = {label: sk for sk, label in cur.fetchall()}
    cur.execute("SELECT team_sk, canonical_name FROM public.dim_team")
    team_map = {name: sk for sk, name in cur.fetchall()}

    for row in enriched:
        if row["season_label"] not in season_map or row["league_code"] not in comp_map:
            continue
        home_sk = team_map.get(row["home_team"])
        away_sk = team_map.get(row["away_team"])
        if home_sk is None or away_sk is None or row["match_date"] is None:
            continue
        uid = match_uid(
            row["league_code"], row["match_date"], row["home_team"], row["away_team"]
        )
        cur.execute(
            """
            INSERT INTO public.fact_match(
                match_uid,
                competition_sk,
                season_sk,
                match_date,
                home_team_sk,
                away_team_sk,
                goals_home,
                goals_away,
                source_system
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (match_uid) DO NOTHING
            """,
            (
                uid,
                comp_map[row["league_code"]],
                season_map[row["season_label"]],
                row["match_date"],
                home_sk,
                away_sk,
                row["goals_home"],
                row["goals_away"],
                row["source_system"],
            ),
        )

    cur.close()
    conn.close()


def main() -> None:
    spark = (
        SparkSession.builder.appName("SoccerBatchETL")
        .config("spark.sql.shuffle.partitions", "8")
        .getOrCreate()
    )

    jdbc_url, props = jdbc_env()
    load_dotenv(ROOT / ".env")

    frames = read_league_frames(spark)
    frames.extend(read_ucl_frames(spark))
    if not frames:
        spark.stop()
        raise RuntimeError(
            "No CSV inputs found. Run scripts/download_raw_data.py first."
        )

    union = frames[0]
    for frame in frames[1:]:
        union = union.unionByName(frame)

    union = union.filter(
        F.col("goals_home").isNotNull() & F.col("goals_away").isNotNull()
    )

    persist_staging(union, jdbc_url, props)
    rows = union.collect()
    upsert_core(rows, jdbc_url, props["user"], props["password"])

    spark.stop()


if __name__ == "__main__":
    main()
