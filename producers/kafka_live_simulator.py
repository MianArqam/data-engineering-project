"""Continuous synthetic soccer event feed for Kafka / Redpanda (`soccer.live.events`)."""
from __future__ import annotations

import json
import os
import random
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from kafka import KafkaProducer

ROOT = Path(__file__).resolve().parents[1]


def db_sample_match_uid() -> tuple[str, str, str]:
    load_dotenv(ROOT / ".env")
    jdbc = os.environ.get("JDBC_URL", "jdbc:postgresql://localhost:5433/soccer_dw")
    body = jdbc.replace("jdbc:postgresql://", "")
    host_port, db = body.split("/", 1)
    host, port = host_port.split(":", 1) if ":" in host_port else (host_port, "5432")
    user = os.environ.get("JDBC_USER", "soccer")
    password = os.environ.get("JDBC_PASSWORD", "soccer_secret")
    try:
        conn = psycopg2.connect(
            host=host, port=int(port), dbname=db, user=user, password=password
        )
        cur = conn.cursor()
        cur.execute(
            """
            SELECT fm.match_uid,
                   home.canonical_name,
                   away.canonical_name
              FROM public.fact_match fm
              JOIN public.dim_team home ON home.team_sk = fm.home_team_sk
              JOIN public.dim_team away ON away.team_sk = fm.away_team_sk
             ORDER BY random()
             LIMIT 1
            """
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
        if row:
            return str(row[0]), str(row[1]), str(row[2])
    except Exception:
        pass
    return (
        "simulated-demo-match",
        "Alpha United",
        "Beta City",
    )


def build_producer(bootstrap: str) -> KafkaProducer:
    return KafkaProducer(
        bootstrap_servers=bootstrap,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda v: v.encode("utf-8") if v else None,
        linger_ms=5,
    )


def emit_loop(topic: str, bootstrap: str) -> None:
    producer = build_producer(bootstrap)
    match_uid, home_name, away_name = db_sample_match_uid()
    minute = 0
    print(f"Streaming demo against match_uid={match_uid} ({home_name} vs {away_name})")
    while True:
        minute = (minute + random.randint(1, 4)) % 125
        team_side = random.choice(["home", "away", "neutral"])
        event_type = random.choices(
            ["pass", "shot", "goal", "foul", "corner"],
            weights=[0.55, 0.15, 0.05, 0.15, 0.1],
            k=1,
        )[0]
        payload = {
            "match_uid": match_uid,
            "simulated_minute": int(minute),
            "event_type": event_type,
            "team_side": team_side,
            "home_label": home_name,
            "away_label": away_name,
            "event_ts": datetime.now(tz=UTC).isoformat(),
        }
        producer.send(topic, key=match_uid, value=payload)
        producer.flush()
        time.sleep(random.uniform(0.4, 1.2))


def main() -> None:
    load_dotenv(ROOT / ".env")
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:19092")
    topic = os.environ.get("KAFKA_TOPIC_LIVE", "soccer.live.events")
    emit_loop(topic, bootstrap)


if __name__ == "__main__":
    main()
