from contextlib import contextmanager

import psycopg2
from psycopg2 import pool

from config import settings

_pool: pool.SimpleConnectionPool | None = None


def _get_pool() -> pool.SimpleConnectionPool:
    global _pool
    if _pool is None:
        _pool = pool.SimpleConnectionPool(1, 10, settings.database_url)
    return _pool


@contextmanager
def get_connection():
    conn = _get_pool().getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _get_pool().putconn(conn)


def create_schema() -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS ingest_runs (
                    id          SERIAL PRIMARY KEY,
                    object_name TEXT NOT NULL,
                    law_name    TEXT,
                    status      TEXT DEFAULT 'pending',
                    chunk_count INTEGER DEFAULT 0,
                    elapsed_ms  INTEGER,
                    error_msg   TEXT,
                    created_at  TIMESTAMP DEFAULT NOW(),
                    updated_at  TIMESTAMP DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS document_chunks (
                    id              SERIAL PRIMARY KEY,
                    run_id          INTEGER REFERENCES ingest_runs(id),
                    object_name     TEXT NOT NULL,
                    chunk_index     INTEGER NOT NULL,
                    char_start      INTEGER,
                    article_number  TEXT,
                    article_title   TEXT,
                    law_name        TEXT,
                    chunk_text      TEXT NOT NULL,
                    chroma_id       TEXT,
                    created_at      TIMESTAMP DEFAULT NOW()
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_run_id ON document_chunks(run_id);
                CREATE INDEX IF NOT EXISTS idx_chunks_law_name ON document_chunks(law_name);
                CREATE INDEX IF NOT EXISTS idx_chunks_article ON document_chunks(article_number);
            """)
