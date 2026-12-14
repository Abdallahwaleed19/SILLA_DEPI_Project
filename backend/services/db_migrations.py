"""
backend/services/db_migrations.py
=================================
Non-destructive SQLite schema migrations for SILLA Price Intelligence,
User Price Reports, and Price Alerts. Preserves all existing tables and data.
"""

import sqlite3
from pathlib import Path
from backend.config import DB_PATH


def ensure_extended_schema(db_path: Path = DB_PATH) -> None:
    """Create new operational tables if they do not already exist."""
    with sqlite3.connect(str(db_path)) as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS price_observations (
                observation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_product_id TEXT,
                provider_product_id TEXT,
                provider_name TEXT NOT NULL,
                store_id TEXT NOT NULL,
                ingredient_id TEXT,
                product_name TEXT NOT NULL,
                product_name_ar TEXT,
                brand TEXT,
                barcode TEXT,
                package_size REAL NOT NULL,
                package_unit TEXT NOT NULL,
                price_egp REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'EGP',
                availability TEXT NOT NULL DEFAULT 'in_stock',
                source_type TEXT NOT NULL,
                source_reference TEXT,
                observed_at TEXT NOT NULL,
                last_verified_at TEXT,
                collected_at TEXT NOT NULL,
                validity_status TEXT NOT NULL DEFAULT 'valid',
                confidence_score REAL NOT NULL DEFAULT 0.85,
                confidence_factors TEXT,
                promotion_info TEXT,
                delivery_info TEXT,
                location_info TEXT,
                UNIQUE(provider_name, store_id, product_name, package_size, package_unit, observed_at, price_egp)
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_price_obs_ing
            ON price_observations(ingredient_id, store_id, observed_at DESC)
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_price_reports (
                report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id TEXT,
                ingredient_id TEXT,
                store_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                package_size REAL,
                package_unit TEXT,
                reported_price_egp REAL NOT NULL,
                availability TEXT NOT NULL DEFAULT 'in_stock',
                observed_date TEXT NOT NULL,
                notes TEXT,
                reporter_fingerprint TEXT,
                moderation_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS price_alerts (
                alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ingredient_id TEXT,
                product_id TEXT,
                product_name TEXT NOT NULL,
                target_price_egp REAL NOT NULL,
                preferred_store_id TEXT,
                notification_channel TEXT NOT NULL DEFAULT 'in_app',
                is_active INTEGER NOT NULL DEFAULT 1,
                last_evaluated_at TEXT,
                last_triggered_price REAL,
                created_at TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shopping_lists (
                list_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL DEFAULT 'My Shopping List',
                budget_egp REAL,
                max_stores INTEGER NOT NULL DEFAULT 2,
                transport_cost_egp REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shopping_list_items (
                item_id INTEGER PRIMARY KEY AUTOINCREMENT,
                list_id INTEGER NOT NULL,
                product_id TEXT,
                ingredient_id TEXT,
                custom_name TEXT NOT NULL,
                brand TEXT,
                category TEXT,
                package_size REAL,
                package_unit TEXT,
                quantity REAL NOT NULL DEFAULT 1.0,
                is_custom INTEGER NOT NULL DEFAULT 0,
                manual_price_egp REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (list_id) REFERENCES shopping_lists(list_id) ON DELETE CASCADE
            )
        """)

        conn.commit()
