"""Database connection and query helpers supporting MySQL (primary) and SQLite (testing)."""

from pathlib import Path
import sqlite3
from typing import Any, Optional
from flask import current_app, g


def _adapt_sql(sql: str, backend: str) -> str:
    """Convert %s parameter placeholders to ? when running against SQLite."""
    if backend == "sqlite":
        return sql.replace("%s", "?")
    return sql


def get_db():
    """Return a per-request database connection stored on Flask g."""
    if "db_conn" not in g:
        backend = current_app.config["DB_BACKEND"]
        if backend == "mysql":
            try:
                import pymysql
                import pymysql.cursors
            except ImportError as exc:
                raise RuntimeError(
                    "PyMySQL is required when DB_BACKEND=mysql. Install with: pip install PyMySQL"
                ) from exc

            g.db_conn = pymysql.connect(
                host=current_app.config["MYSQL_HOST"],
                port=current_app.config["MYSQL_PORT"],
                user=current_app.config["MYSQL_USER"],
                password=current_app.config["MYSQL_PASSWORD"],
                database=current_app.config["MYSQL_DATABASE"],
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
        elif backend == "sqlite":
            db_path = Path(current_app.config["SQLITE_PATH"])
            db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path), detect_types=sqlite3.PARSE_DECLTYPES)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            g.db_conn = conn
        else:
            raise ValueError(f"Unsupported DB_BACKEND: {backend}")
    return g.db_conn


def close_db(exception: Optional[BaseException] = None) -> None:
    """Close the per-request database connection at teardown."""
    conn = g.pop("db_conn", None)
    if conn is not None:
        conn.close()


def _row_to_dict(row: Any) -> Optional[dict]:
    if row is None:
        return None
    return dict(row)


def query_all(sql: str, params: tuple = ()) -> list[dict]:
    """Execute a SELECT query and return all rows as a list of dicts."""
    backend = current_app.config["DB_BACKEND"]
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    try:
        cur.execute(adapted, params)
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        cur.close()


def query_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """Execute a SELECT query and return the first row as a dict or None."""
    backend = current_app.config["DB_BACKEND"]
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    try:
        cur.execute(adapted, params)
        row = cur.fetchone()
        return _row_to_dict(row)
    finally:
        cur.close()


def execute(sql: str, params: tuple = ()) -> int:
    """Execute an INSERT/UPDATE/DELETE statement, commit, and return lastrowid or rowcount."""
    backend = current_app.config["DB_BACKEND"]
    conn = get_db()
    adapted = _adapt_sql(sql, backend)
    cur = conn.cursor()
    try:
        cur.execute(adapted, params)
        conn.commit()
        return cur.lastrowid if cur.lastrowid else cur.rowcount
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def init_sqlite_db(schema_path: Path) -> None:
    """Initialize SQLite tables from database/sqlite_schema.sql."""
    conn = get_db()
    with open(schema_path, "r", encoding="utf-8") as fh:
        conn.executescript(fh.read())
    conn.commit()
