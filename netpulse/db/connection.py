"""
Database connection management.

Uses SQLite with Write-Ahead Logging (WAL) and busy timeouts for safe concurrent
reads (Flask API) and writes (background polling worker). Structured around a
DATABASE_URL so a PostgreSQL adapter (e.g., psycopg) can replace SQLite later.
"""

from contextlib import contextmanager
import sqlite3
from typing import Iterator


def resolve_sqlite_path(database_url_or_path: str) -> str:
    """Resolve either a plain filesystem path or a sqlite:/// URL to a file path."""
    if database_url_or_path.startswith("sqlite:///"):
        return database_url_or_path[len("sqlite:///") :]
    if database_url_or_path.startswith("postgresql://") or database_url_or_path.startswith("postgres://"):
        raise NotImplementedError(
            "PostgreSQL URL detected. Install psycopg and implement the PostgreSQL connection driver in netpulse/db/connection.py."
        )
    return database_url_or_path


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection configured for concurrent NOC polling."""
    resolved = resolve_sqlite_path(db_path)
    conn = sqlite3.connect(resolved, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db_session(db_path: str) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and closes."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
