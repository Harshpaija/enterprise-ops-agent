import logging
import os
import sqlite3
from typing import Any, Dict, List
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

logger = logging.getLogger(__name__)

SQLITE_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "enterprise_ops.db")

DDL_STATEMENTS = """
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id SERIAL PRIMARY KEY,
    vendor_name VARCHAR(100) UNIQUE NOT NULL,
    tier VARCHAR(20) NOT NULL CHECK (tier IN ('Gold', 'Silver', 'Standard')),
    contact_email VARCHAR(120) NOT NULL,
    contract_doc_name VARCHAR(120) NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id SERIAL PRIMARY KEY,
    sku VARCHAR(50) UNIQUE NOT NULL,
    product_name VARCHAR(120) NOT NULL,
    category VARCHAR(50) NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    order_date DATE NOT NULL,
    quarter VARCHAR(10) NOT NULL CHECK (quarter IN ('Q1', 'Q2', 'Q3', 'Q4')),
    region VARCHAR(50) NOT NULL CHECK (region IN ('North', 'South', 'East', 'West')),
    product_id INT NOT NULL REFERENCES products(product_id),
    quantity INT NOT NULL,
    total_revenue NUMERIC(12, 2) NOT NULL,
    status VARCHAR(30) NOT NULL CHECK (status IN ('Delivered', 'Delayed', 'Cancelled'))
);

CREATE TABLE IF NOT EXISTS shipments (
    shipment_id SERIAL PRIMARY KEY,
    order_id INT UNIQUE NOT NULL REFERENCES orders(order_id),
    vendor_id INT NOT NULL REFERENCES vendors(vendor_id),
    promised_days INT NOT NULL,
    actual_days INT NOT NULL,
    delay_days INT GENERATED ALWAYS AS (GREATEST(actual_days - promised_days, 0)) STORED,
    sla_breached BOOLEAN NOT NULL
);
"""

SQLITE_DDL_STATEMENTS = """
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor_name TEXT UNIQUE NOT NULL,
    tier TEXT NOT NULL CHECK (tier IN ('Gold', 'Silver', 'Standard')),
    contact_email TEXT NOT NULL,
    contract_doc_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT UNIQUE NOT NULL,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_date TEXT NOT NULL,
    quarter TEXT NOT NULL CHECK (quarter IN ('Q1', 'Q2', 'Q3', 'Q4')),
    region TEXT NOT NULL CHECK (region IN ('North', 'South', 'East', 'West')),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    total_revenue REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Delivered', 'Delayed', 'Cancelled'))
);

CREATE TABLE IF NOT EXISTS shipments (
    shipment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER UNIQUE NOT NULL REFERENCES orders(order_id),
    vendor_id INTEGER NOT NULL REFERENCES vendors(vendor_id),
    promised_days INTEGER NOT NULL,
    actual_days INTEGER NOT NULL,
    delay_days INTEGER GENERATED ALWAYS AS (MAX(actual_days - promised_days, 0)) STORED,
    sla_breached INTEGER NOT NULL
);
"""

_pool: ConnectionPool | None = None
_use_sqlite_fallback: bool = False


def check_postgres_health() -> bool:
    global _use_sqlite_fallback
    try:
        with psycopg.connect(settings.POSTGRES_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                res = cur.fetchone()
                _use_sqlite_fallback = False
                return bool(res)
    except Exception:
        _use_sqlite_fallback = True
        return False


def get_connection_pool() -> ConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        _pool = ConnectionPool(
            conninfo=settings.POSTGRES_URL,
            min_size=2,
            max_size=20,
            timeout=5.0,
            open=True,
            kwargs={"row_factory": dict_row}
        )
    return _pool


def close_connection_pool() -> None:
    global _pool
    if _pool is not None and not _pool.closed:
        _pool.close()
        _pool = None


def init_db() -> None:
    """Initializes the database schema for PostgreSQL or fallback SQLite."""
    global _use_sqlite_fallback
    try:
        with psycopg.connect(settings.POSTGRES_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(DDL_STATEMENTS)
            conn.commit()
        logger.info("PostgreSQL database schema initialized successfully.")
        _use_sqlite_fallback = False
        return
    except Exception as e:
        logger.warning(f"PostgreSQL unavailable ({e}). Initializing SQLite fallback schema at {SQLITE_DB_PATH}.")
        _use_sqlite_fallback = True
        with sqlite3.connect(SQLITE_DB_PATH) as conn:
            conn.executescript(SQLITE_DDL_STATEMENTS)
            conn.commit()


def run_safe_query(query: str, params: tuple | None = None) -> List[Dict[str, Any]]:
    """
    Executes a query under an explicit read-only context.
    Returns rows as a list of dictionaries.
    """
    global _use_sqlite_fallback

    if not _use_sqlite_fallback:
        try:
            pool = get_connection_pool()
            with pool.connection() as conn:
                conn.read_only = True
                conn.autocommit = False
                try:
                    with conn.cursor(row_factory=dict_row) as cur:
                        cur.execute("SET TRANSACTION READ ONLY;")
                        cur.execute(query, params or ())
                        if cur.description is None:
                            return []
                        rows = cur.fetchall()
                        serializable_rows = []
                        for row in rows:
                            item = {}
                            for k, v in row.items():
                                if hasattr(v, "isoformat"):
                                    item[k] = v.isoformat()
                                elif hasattr(v, "__float__"):
                                    item[k] = float(v)
                                else:
                                    item[k] = v
                            serializable_rows.append(item)
                        return serializable_rows
                finally:
                    conn.rollback()
        except Exception as e:
            logger.warning(f"PostgreSQL query failed ({e}), routing to SQLite fallback.")
            _use_sqlite_fallback = True

    # Fallback to local SQLite
    sqlite_query = query.replace("TRUE", "1").replace("true", "1").replace("FALSE", "0").replace("false", "0")
    with sqlite3.connect(SQLITE_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(sqlite_query, params or ())
        rows = cur.fetchall()
        serializable_rows = []
        for r in rows:
            d = dict(r)
            if "sla_breached" in d:
                d["sla_breached"] = bool(d["sla_breached"])
            serializable_rows.append(d)
        return serializable_rows


def get_database_schema_ddl() -> str:
    return DDL_STATEMENTS.strip()
