"""Centralized database configuration for SILLA."""

from database.config import (
    PROJECT_ROOT,
    DATA_ENG_DB_DIR,
    STAGING_DB_PATH,
    PRODUCTION_DB_PATH,
    DEFAULT_DB_PATH,
    get_db_path,
)

__all__ = [
    "PROJECT_ROOT",
    "DATA_ENG_DB_DIR",
    "STAGING_DB_PATH",
    "PRODUCTION_DB_PATH",
    "DEFAULT_DB_PATH",
    "get_db_path",
]
