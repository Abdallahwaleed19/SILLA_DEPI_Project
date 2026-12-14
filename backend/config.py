"""
backend/config.py
=================
Configuration settings for SILLA Backend API.
Reads from environment variables with sensible production & development defaults.
"""

import os
from pathlib import Path
from typing import List

# Root project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Database paths
DEFAULT_SQLITE_PATH = BASE_DIR / "modules" / "data_engineering" / "database" / "silla_staging.db"
DB_PATH = Path(os.getenv("SILLA_DB_PATH", str(DEFAULT_SQLITE_PATH)))

# PostgreSQL URL if available
DATABASE_URL = os.getenv("DATABASE_URL", None)

# Server settings
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8000))
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

# CORS settings
CORS_ORIGINS: List[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:3000",
]
EXTRA_CORS = os.getenv("CORS_ORIGINS")
if EXTRA_CORS:
    CORS_ORIGINS.extend([origin.strip() for origin in EXTRA_CORS.split(",") if origin.strip()])

# Frontend build path (for single-container production serving)
DEFAULT_FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
FRONTEND_DIST_DIR = Path(os.getenv("FRONTEND_DIST_DIR", str(DEFAULT_FRONTEND_DIST)))

# Price Intelligence Freshness Thresholds (configurable via env)
FRESHNESS_LIVE_HOURS = int(os.getenv("SILLA_FRESHNESS_LIVE_HOURS", "6"))
FRESHNESS_RECENT_DAYS = int(os.getenv("SILLA_FRESHNESS_RECENT_DAYS", "14"))
FRESHNESS_AGING_DAYS = int(os.getenv("SILLA_FRESHNESS_AGING_DAYS", "45"))
FRESHNESS_STALE_DAYS = int(os.getenv("SILLA_FRESHNESS_STALE_DAYS", "90"))

# Provider reliability & security settings
PROVIDER_TIMEOUT_SEC = float(os.getenv("SILLA_PROVIDER_TIMEOUT_SEC", "5.0"))
PROVIDER_MAX_RETRIES = int(os.getenv("SILLA_PROVIDER_MAX_RETRIES", "2"))
PROVIDER_CIRCUIT_FAILURES = int(os.getenv("SILLA_PROVIDER_CIRCUIT_FAILURES", "3"))
PROVIDER_CIRCUIT_COOLDOWN_SEC = int(os.getenv("SILLA_PROVIDER_CIRCUIT_COOLDOWN_SEC", "60"))
ADMIN_API_TOKEN = os.getenv("SILLA_ADMIN_TOKEN", "")
RATE_LIMIT_PER_MINUTE = int(os.getenv("SILLA_RATE_LIMIT_PER_MINUTE", "120"))
