"""
database/config.py
==================
Centralized SQLite database path configuration for SILLA.
Preserves the underlying Data Engineering database files without moving or mutating them.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_ENG_DB_DIR = PROJECT_ROOT / "modules" / "data_engineering" / "database"

STAGING_DB_PATH = DATA_ENG_DB_DIR / "silla_staging.db"
PRODUCTION_DB_PATH = DATA_ENG_DB_DIR / "silla.db"
DEFAULT_DB_PATH = STAGING_DB_PATH


def get_db_path() -> Path:
    """Return active SQLite database path (respecting SILLA_DB_PATH env var)."""
    return Path(os.getenv("SILLA_DB_PATH", str(DEFAULT_DB_PATH)))
