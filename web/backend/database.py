"""Shared PostgreSQL access for the custom web/API tier."""
from __future__ import annotations

import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _conn_params():
    load_dotenv(ROOT / ".env")
    jdbc = os.environ.get("JDBC_URL", "jdbc:postgresql://localhost:5433/soccer_dw")
    jdbc = jdbc.replace("jdbc:postgresql://", "").replace("postgresql://", "")
    host_port, db_part = jdbc.split("/", 1)
    dbname = db_part.split("?", 1)[0]
    host, port = (
        host_port.split(":", 1) if ":" in host_port else (host_port, "5432")
    )
    return {
        "host": host,
        "port": int(port),
        "dbname": dbname,
        "user": os.environ.get("JDBC_USER", "soccer"),
        "password": os.environ.get("JDBC_PASSWORD", "soccer_secret"),
    }


@contextmanager
def get_conn():
    conn = psycopg2.connect(**_conn_params())
    try:
        yield conn
    finally:
        conn.close()


def fetch_all(
    sql: str, params: tuple | list | dict | None = None
) -> list[dict]:
    # Important: `{}` must not collapse to () — psycopg2 needs a dict or tuple.
    bind: tuple | dict = params if params is not None else ()
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, bind)
            rows = cur.fetchall()
            return [dict(row) for row in rows]
