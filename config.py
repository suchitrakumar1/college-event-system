"""Application configuration and MySQL database connection helpers."""

from contextlib import contextmanager
from datetime import timedelta
import os

from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error, pooling

load_dotenv()


class Config:
    """Flask application and database configuration loaded from environment."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me-in-production")
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "college_events")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    EVENT_CATEGORIES = (
        "Technical",
        "Cultural",
        "Sports",
        "Workshop",
        "Seminar",
        "Hackathon",
        "Other",
    )
    EVENT_STATUSES = ("upcoming", "ongoing", "completed", "cancelled")
    REGISTRATION_STATUSES = ("confirmed", "waitlisted", "cancelled")


_connection_pool = None


def _get_pool():
    """Lazily create and return a MySQL connection pool."""
    global _connection_pool
    if _connection_pool is None:
        _connection_pool = pooling.MySQLConnectionPool(
            pool_name="college_events_pool",
            pool_size=5,
            pool_reset_session=True,
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset="utf8mb4",
            use_unicode=True,
            autocommit=False,
        )
    return _connection_pool


def get_db_connection():
    """Obtain a MySQL connection from the pool, falling back to a direct connection."""
    try:
        return _get_pool().get_connection()
    except Error:
        return mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset="utf8mb4",
            use_unicode=True,
            autocommit=False,
        )


@contextmanager
def db_cursor(dictionary=True, commit=False):
    """Context manager yielding a MySQL cursor and safely handling transactions.

    Args:
        dictionary: Return rows as dictionaries when True, tuples when False.
        commit: Commit the transaction automatically on clean exit when True.
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
