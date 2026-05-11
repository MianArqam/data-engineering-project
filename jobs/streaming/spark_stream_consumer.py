"""Spark Structured Streaming: soccer.live.events -> PostgreSQL live tables."""
from __future__ import annotations

import os
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    IntegerType,
    StringType,
    StructField,
    StructType,
)

ROOT = Path(__file__).resolve().parents[2]


EVENT_SCHEMA = StructType(
    [
        StructField("match_uid", StringType()),
        StructField("simulated_minute", IntegerType()),
        StructField("event_type", StringType()),
        StructField("team_side", StringType()),
        StructField("home_label", StringType(), True),
        StructField("away_label", StringType(), True),
        StructField("event_ts", StringType()),
    ]
)


def pg_connect():
    load_dotenv(ROOT / ".env")
    jdbc = os.environ.get("JDBC_URL", "jdbc:postgresql://localhost:5433/soccer_dw")
    body = jdbc.replace("jdbc:postgresql://", "")
    host_port, db = body.split("/", 1)
    host, port = host_port.split(":", 1) if ":" in host_port else (host_port, "5432")
    return psycopg2.connect(
        host=host,
        port=int(port),
        dbname=db,
        user=os.environ.get("JDBC_USER", "soccer"),
        password=os.environ.get("JDBC_PASSWORD", "soccer_secret"),
    )


def upsert_metrics(cur, window_end, match_uid, event_count, goal_events) -> None:
    cur.execute(
        """
        INSERT INTO public.live_window_metrics(window_end, match_uid, event_count, goal_events)
        VALUES (%s,%s,%s,%s)
        ON CONFLICT (window_end, match_uid)
        DO UPDATE SET
            event_count = EXCLUDED.event_count,
            goal_events = EXCLUDED.goal_events,
            updated_at = NOW()
        """,
        (window_end, match_uid, event_count, goal_events),
    )


def bump_goals(cur, match_uid, home_inc: int, away_inc: int) -> None:
    cur.execute(
        """
        INSERT INTO public.live_match_state(match_uid, home_goals_estimate, away_goals_estimate, last_event_ts)
        VALUES (%s, %s, %s, NOW())
        ON CONFLICT (match_uid) DO UPDATE SET
            home_goals_estimate = public.live_match_state.home_goals_estimate + EXCLUDED.home_goals_estimate,
            away_goals_estimate = public.live_match_state.away_goals_estimate + EXCLUDED.away_goals_estimate,
            last_event_ts = NOW()
        """,
        (match_uid, home_inc, away_inc),
    )


def process_batch(batch_df, batch_id: int) -> None:
    if batch_df.limit(1).count() == 0:
        return

    parsed = batch_df.select(
        F.from_json(F.col("value").cast("string"), EVENT_SCHEMA).alias("payload")
    ).select("payload.*")

    hydrated = parsed.withColumn(
        "event_ts", F.to_timestamp(F.col("event_ts"))
    ).filter(F.col("event_ts").isNotNull())

    rows = hydrated.collect()
    conn = pg_connect()
    conn.autocommit = True
    cur = conn.cursor()

    for row in rows:
        cur.execute(
            """
            INSERT INTO public.live_event_log(match_uid, simulated_minute, event_type, actor_team, meta)
            VALUES (%s,%s,%s,%s,%s::jsonb)
            """,
            (
                row["match_uid"],
                int(row["simulated_minute"]),
                row["event_type"],
                row["team_side"],
                psycopg2.extras.Json(
                    {
                        "home": row["home_label"],
                        "away": row["away_label"],
                    }
                ),
            ),
        )
        if row["event_type"] == "goal":
            if row["team_side"] == "home":
                bump_goals(cur, row["match_uid"], 1, 0)
            elif row["team_side"] == "away":
                bump_goals(cur, row["match_uid"], 0, 1)

    windows = (
        hydrated.groupBy(
            F.window(F.col("event_ts"), "60 seconds"),
            F.col("match_uid"),
        )
        .agg(
            F.count("*").alias("event_count"),
            F.sum(F.when(F.col("event_type") == "goal", 1).otherwise(0)).alias(
                "goal_events"
            ),
        )
        .collect()
    )

    for w in windows:
        window_meta = w["window"]
        end_stamp = getattr(window_meta, "end", window_meta["end"])
        win_end = end_stamp.replace(tzinfo=None) if end_stamp.tzinfo else end_stamp
        upsert_metrics(
            cur,
            win_end,
            w["match_uid"],
            int(w["event_count"]),
            int(w["goal_events"] or 0),
        )

    cur.close()
    conn.close()


def main() -> None:
    load_dotenv(ROOT / ".env")

    bootstrap = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:19092")
    topic = os.environ.get("KAFKA_TOPIC_LIVE", "soccer.live.events")
    checkpoint = str(ROOT / "checkpoints" / "spark_stream_consumer")

    spark = SparkSession.builder.appName("SoccerStreamConsumer").getOrCreate()

    spark.sparkContext.setLogLevel("WARN")

    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", bootstrap)
        .option("subscribe", topic)
        .option("startingOffsets", "latest")
        .load()
    )

    query = (
        raw.writeStream.outputMode("append")
        .foreachBatch(process_batch)
        .option("checkpointLocation", checkpoint)
        .start()
    )

    query.awaitTermination()


if __name__ == "__main__":
    main()
