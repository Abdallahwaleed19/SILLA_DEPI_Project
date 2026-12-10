"""
backend/services/price_intelligence.py
======================================
Resilient Grocery Price Intelligence Layer for SILLA.

Provides:
- Unified PriceProvider abstraction with circuit breakers, caching, and error isolation.
- Transparent PriceFreshness classification based on configurable thresholds.
- Historical price observation storage (preserves history, deduplicates).
- Intelligent fallback logic (never silently labels stale or estimated prices as live).
- Secure manual CSV price import & user-submitted price reports (unverified until moderated).
- Price alerts evaluation.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import (
    DB_PATH,
    FRESHNESS_AGING_DAYS,
    FRESHNESS_LIVE_HOURS,
    FRESHNESS_RECENT_DAYS,
    FRESHNESS_STALE_DAYS,
    PROVIDER_CIRCUIT_COOLDOWN_SEC,
    PROVIDER_CIRCUIT_FAILURES,
    PROVIDER_MAX_RETRIES,
)
from backend.services.db_migrations import ensure_extended_schema


class PriceFreshness(str, Enum):
    LIVE_VERIFIED = "live_verified"
    RECENTLY_OBSERVED = "recently_observed"
    AGING = "aging"
    STALE = "stale"
    ESTIMATED = "estimated"
    UNAVAILABLE = "unavailable"


@dataclass
class PriceOffer:
    canonical_product_id: str
    provider_product_id: str
    provider_name: str
    store_id: str
    store_name: str
    ingredient_id: Optional[str]
    product_name: str
    product_name_ar: Optional[str]
    brand: Optional[str]
    package_size: float
    package_unit: str
    price_egp: Optional[float]
    currency: str = "EGP"
    availability: str = "in_stock"
    source_type: str = "dataset"
    source_reference: Optional[str] = None
    observed_at: Optional[str] = None
    last_verified_at: Optional[str] = None
    freshness: str = PriceFreshness.RECENTLY_OBSERVED.value
    is_verified: bool = True
    confidence_score: float = 0.85
    confidence_factors: List[str] = field(default_factory=list)
    promotion_info: Optional[str] = None
    delivery_info: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def parse_timestamp(ts: Optional[str]) -> Optional[datetime]:
    """Parse ISO date or datetime string into UTC-aware datetime."""
    if not ts:
        return None
    s = str(ts).strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def classify_freshness(
    observed_at: Optional[str],
    source_type: str = "dataset",
    availability: str = "in_stock",
    now: Optional[datetime] = None,
) -> Tuple[PriceFreshness, float, List[str]]:
    """
    Classify price freshness and compute an explainable confidence score.
    Never labels cached/historical or estimated prices as live_verified.
    """
    if availability == "unavailable" or availability == "out_of_stock":
        return PriceFreshness.UNAVAILABLE, 0.0, ["marked_unavailable"]
    if source_type == "estimated":
        return PriceFreshness.ESTIMATED, 0.35, ["category_median_estimate"]

    dt = parse_timestamp(observed_at)
    if dt is None:
        return PriceFreshness.STALE, 0.40, ["missing_observation_timestamp"]

    ref_now = now or datetime.now(timezone.utc)
    age_hours = max(0.0, (ref_now - dt).total_seconds() / 3600.0)
    age_days = age_hours / 24.0

    factors = [f"source:{source_type}", f"age_days:{round(age_days, 1)}"]

    if source_type in ("official_api", "live_feed") and age_hours <= FRESHNESS_LIVE_HOURS:
        return PriceFreshness.LIVE_VERIFIED, 0.98, factors + ["within_live_window"]
    if age_days <= FRESHNESS_RECENT_DAYS:
        score = 0.90 if source_type in ("manual_verified", "official_api") else 0.85
        return PriceFreshness.RECENTLY_OBSERVED, score, factors + ["within_recent_window"]
    if age_days <= FRESHNESS_AGING_DAYS:
        return PriceFreshness.AGING, 0.68, factors + ["aging_observation"]
    return PriceFreshness.STALE, 0.45, factors + [f"exceeded_{FRESHNESS_AGING_DAYS}d_threshold"]


class PriceProvider(ABC):
    """Base interface for isolated grocery price providers with circuit breaker & caching."""

    name: str = "base"
    enabled: bool = True

    def __init__(self, cache_ttl_sec: int = 60):
        self.cache_ttl_sec = cache_ttl_sec
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self.failure_count: int = 0
        self.open_until: float = 0.0
        self.last_error: Optional[str] = None
        self.total_requests: int = 0
        self.total_failures: int = 0

    def is_circuit_open(self) -> bool:
        if self.open_until and time.time() < self.open_until:
            return True
        if self.open_until and time.time() >= self.open_until:
            self.open_until = 0.0
            self.failure_count = 0
        return False

    def record_success(self) -> None:
        self.failure_count = 0
        self.open_until = 0.0
        self.last_error = None

    def record_failure(self, err: str) -> None:
        self.failure_count += 1
        self.total_failures += 1
        self.last_error = err
        if self.failure_count >= PROVIDER_CIRCUIT_FAILURES:
            self.open_until = time.time() + PROVIDER_CIRCUIT_COOLDOWN_SEC

    def _get_cached(self, key: str) -> Optional[Any]:
        entry = self._cache.get(key)
        if entry and (time.time() - entry[0]) < self.cache_ttl_sec:
            return entry[1]
        return None

    def _set_cached(self, key: str, value: Any) -> None:
        self._cache[key] = (time.time(), value)

    def execute_with_resilience(self, cache_key: str, fn, *args, **kwargs):
        if not self.enabled:
            return []
        if self.is_circuit_open():
            return []
        cached = self._get_cached(cache_key)
        if cached is not None:
            return cached

        self.total_requests += 1
        last_exc = None
        for attempt in range(PROVIDER_MAX_RETRIES + 1):
            try:
                result = fn(*args, **kwargs)
                self.record_success()
                self._set_cached(cache_key, result)
                return result
            except Exception as exc:
                last_exc = exc
                if attempt < PROVIDER_MAX_RETRIES:
                    time.sleep(0.05 * (2 ** attempt))
        self.record_failure(str(last_exc))
        return []

    def health_status(self) -> Dict[str, Any]:
        circuit = "open" if self.is_circuit_open() else "closed"
        status = "disabled" if not self.enabled else ("degraded" if circuit == "open" else "healthy")
        return {
            "provider": self.name,
            "enabled": self.enabled,
            "status": status,
            "circuit_breaker": circuit,
            "failure_count": self.failure_count,
            "total_requests": self.total_requests,
            "total_failures": self.total_failures,
            "last_error": self.last_error,
        }

    @abstractmethod
    def get_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        ...

    @abstractmethod
    def search_products(self, query: str, limit: int = 20) -> List[PriceOffer]:
        ...


class DatasetProvider(PriceProvider):
    """Reads verified product & historical price records from SILLA's SQLite dataset."""

    name = "silla_dataset"

    def __init__(self, db_path: Path = DB_PATH):
        super().__init__(cache_ttl_sec=60)
        self.db_path = Path(db_path)

    def _query_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        sql = """
            SELECT p.product_id, p.product_name, p.product_name_ar, p.brand,
                   p.ingredient_id, p.package_size, p.package_unit, p.price_egp,
                   p.store_id, s.store_name, p.availability, p.collection_date,
                   p.price_source_type, p.source_id
            FROM products p
            LEFT JOIN stores s ON p.store_id = s.store_id
            WHERE p.ingredient_id = ?
        """
        params: List[Any] = [ingredient_id]
        if store_id:
            sql += " AND p.store_id = ?"
            params.append(store_id)
        sql += " ORDER BY p.price_egp ASC"

        offers: List[PriceOffer] = []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute(sql, params).fetchall():
                avail = (r["availability"] or "in_stock").lower()
                src_type = r["price_source_type"] or "dataset"
                freshness, conf, factors = classify_freshness(
                    r["collection_date"], source_type=src_type, availability=avail
                )
                offers.append(PriceOffer(
                    canonical_product_id=r["product_id"],
                    provider_product_id=r["product_id"],
                    provider_name=self.name,
                    store_id=r["store_id"],
                    store_name=r["store_name"] or r["store_id"],
                    ingredient_id=r["ingredient_id"],
                    product_name=r["product_name"],
                    product_name_ar=r["product_name_ar"],
                    brand=r["brand"],
                    package_size=float(r["package_size"] or 0),
                    package_unit=r["package_unit"] or "unit",
                    price_egp=float(r["price_egp"]) if r["price_egp"] is not None else None,
                    availability=avail,
                    source_type=src_type,
                    source_reference=r["source_id"],
                    observed_at=r["collection_date"],
                    last_verified_at=r["collection_date"],
                    freshness=freshness.value,
                    is_verified=True,
                    confidence_score=conf,
                    confidence_factors=factors,
                ))
        return offers

    def get_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        return self.execute_with_resilience(
            f"offers:{ingredient_id}:{store_id}", self._query_offers, ingredient_id, store_id
        )

    def _search(self, query: str, limit: int = 20) -> List[PriceOffer]:
        like = f"%{query.strip()}%"
        sql = """
            SELECT p.product_id, p.product_name, p.product_name_ar, p.brand,
                   p.ingredient_id, p.package_size, p.package_unit, p.price_egp,
                   p.store_id, s.store_name, p.availability, p.collection_date,
                   p.price_source_type, p.source_id
            FROM products p
            LEFT JOIN stores s ON p.store_id = s.store_id
            WHERE p.product_name LIKE ? OR p.product_name_ar LIKE ? OR p.brand LIKE ?
            ORDER BY p.price_egp ASC
            LIMIT ?
        """
        offers: List[PriceOffer] = []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute(sql, (like, like, like, limit)).fetchall():
                avail = (r["availability"] or "in_stock").lower()
                src_type = r["price_source_type"] or "dataset"
                freshness, conf, factors = classify_freshness(
                    r["collection_date"], source_type=src_type, availability=avail
                )
                offers.append(PriceOffer(
                    canonical_product_id=r["product_id"],
                    provider_product_id=r["product_id"],
                    provider_name=self.name,
                    store_id=r["store_id"],
                    store_name=r["store_name"] or r["store_id"],
                    ingredient_id=r["ingredient_id"],
                    product_name=r["product_name"],
                    product_name_ar=r["product_name_ar"],
                    brand=r["brand"],
                    package_size=float(r["package_size"] or 0),
                    package_unit=r["package_unit"] or "unit",
                    price_egp=float(r["price_egp"]) if r["price_egp"] is not None else None,
                    availability=avail,
                    source_type=src_type,
                    source_reference=r["source_id"],
                    observed_at=r["collection_date"],
                    last_verified_at=r["collection_date"],
                    freshness=freshness.value,
                    is_verified=True,
                    confidence_score=conf,
                    confidence_factors=factors,
                ))
        return offers

    def search_products(self, query: str, limit: int = 20) -> List[PriceOffer]:
        return self.execute_with_resilience(f"search:{query}:{limit}", self._search, query, limit)


class ManualPriceProvider(PriceProvider):
    """Reads admin-verified manual and CSV-imported price observations."""

    name = "manual_verified"

    def __init__(self, db_path: Path = DB_PATH):
        super().__init__(cache_ttl_sec=15)
        self.db_path = Path(db_path)

    def _query_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        sql = """
            SELECT po.*, s.store_name
            FROM price_observations po
            LEFT JOIN stores s ON po.store_id = s.store_id
            WHERE po.ingredient_id = ? AND po.validity_status = 'valid'
        """
        params: List[Any] = [ingredient_id]
        if store_id:
            sql += " AND po.store_id = ?"
            params.append(store_id)
        sql += " ORDER BY po.observed_at DESC, po.price_egp ASC"

        offers: List[PriceOffer] = []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute(sql, params).fetchall():
                freshness, conf, factors = classify_freshness(
                    r["observed_at"], source_type=r["source_type"], availability=r["availability"]
                )
                offers.append(PriceOffer(
                    canonical_product_id=r["canonical_product_id"] or f"OBS_{r['observation_id']}",
                    provider_product_id=r["provider_product_id"] or f"OBS_{r['observation_id']}",
                    provider_name=r["provider_name"],
                    store_id=r["store_id"],
                    store_name=r["store_name"] or r["store_id"],
                    ingredient_id=r["ingredient_id"],
                    product_name=r["product_name"],
                    product_name_ar=r["product_name_ar"],
                    brand=r["brand"],
                    package_size=float(r["package_size"]),
                    package_unit=r["package_unit"],
                    price_egp=float(r["price_egp"]),
                    availability=r["availability"],
                    source_type=r["source_type"],
                    source_reference=r["source_reference"],
                    observed_at=r["observed_at"],
                    last_verified_at=r["last_verified_at"],
                    freshness=freshness.value,
                    is_verified=True,
                    confidence_score=conf,
                    confidence_factors=factors,
                    promotion_info=r["promotion_info"],
                    delivery_info=r["delivery_info"],
                ))
        return offers

    def get_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        return self.execute_with_resilience(
            f"manual_offers:{ingredient_id}:{store_id}", self._query_offers, ingredient_id, store_id
        )

    def search_products(self, query: str, limit: int = 20) -> List[PriceOffer]:
        return []


class ExternalAPIProvider(PriceProvider):
    """
    Isolated adapter slot for authorized live supermarket APIs.
    Disabled by default until real API endpoint & credentials are configured.
    Never fabricates live prices when unconfigured.
    """

    name = "external_supermarket_api"

    def __init__(self, enabled: bool = False):
        super().__init__(cache_ttl_sec=120)
        self.enabled = enabled

    def get_offers(self, ingredient_id: str, store_id: Optional[str] = None) -> List[PriceOffer]:
        return []

    def search_products(self, query: str, limit: int = 20) -> List[PriceOffer]:
        return []


class PriceIntelligenceService:
    """Unified orchestrator for grocery price intelligence, history, imports, reports, and alerts."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)
        ensure_extended_schema(self.db_path)
        self.providers: List[PriceProvider] = [
            ManualPriceProvider(self.db_path),
            DatasetProvider(self.db_path),
            ExternalAPIProvider(enabled=False),
        ]

    def get_provider_health(self) -> List[Dict[str, Any]]:
        return [p.health_status() for p in self.providers]

    def get_offers_with_fallback(
        self, ingredient_id: str, store_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Retrieve price offers across providers with transparent freshness & fallback.
        Never promotes stale or estimated prices to live_verified.
        """
        if not isinstance(store_id, str):
            store_id = None
        all_offers: List[PriceOffer] = []
        provider_errors: List[str] = []

        for provider in self.providers:
            if not provider.enabled:
                continue
            offers = provider.get_offers(ingredient_id, store_id)
            if provider.last_error:
                provider_errors.append(f"{provider.name}: {provider.last_error}")
            all_offers.extend(offers)

        # Deduplicate by (store_id, product_name, package_size, package_unit) keeping newest/highest confidence
        seen: Dict[Tuple[str, str, float, str], PriceOffer] = {}
        for o in all_offers:
            key = (o.store_id, o.product_name.lower(), o.package_size, o.package_unit.lower())
            if key not in seen or o.confidence_score > seen[key].confidence_score:
                seen[key] = o

        ranked = sorted(
            seen.values(),
            key=lambda x: (
                0 if x.availability == "in_stock" else 1,
                -(x.confidence_score),
                x.price_egp if x.price_egp is not None else 1e9,
            ),
        )

        # Include unverified user reports separately (never mixed as verified!)
        user_reports = self._get_user_reports(ingredient_id=ingredient_id, store_id=store_id)

        if ranked:
            freshness_summary = ranked[0].freshness
            return {
                "ingredient_id": ingredient_id,
                "status": "ok",
                "freshness_summary": freshness_summary,
                "offers": [o.to_dict() for o in ranked],
                "user_reported_unverified": user_reports,
                "provider_errors": provider_errors,
            }

        # Fallback: check if we can provide a clearly labeled category-median estimate
        est = self._estimate_from_category(ingredient_id)
        if est is not None:
            return {
                "ingredient_id": ingredient_id,
                "status": "estimated_only",
                "freshness_summary": PriceFreshness.ESTIMATED.value,
                "offers": [],
                "estimated_reference": est,
                "user_reported_unverified": user_reports,
                "provider_errors": provider_errors,
            }

        return {
            "ingredient_id": ingredient_id,
            "status": PriceFreshness.UNAVAILABLE.value,
            "freshness_summary": PriceFreshness.UNAVAILABLE.value,
            "offers": [],
            "user_reported_unverified": user_reports,
            "provider_errors": provider_errors,
        }

    def _estimate_from_category(self, ingredient_id: str) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            ing = conn.execute(
                "SELECT category, canonical_name_en, canonical_name_ar FROM ingredients WHERE ingredient_id = ?",
                (ingredient_id,),
            ).fetchone()
            if not ing:
                return None
            prices = [
                r[0]
                for r in conn.execute(
                    "SELECT price_egp FROM products WHERE category = ? AND price_egp > 0",
                    (ing["category"],),
                ).fetchall()
            ]
            if not prices:
                return None
            prices.sort()
            median_price = prices[len(prices) // 2]
            return {
                "ingredient_id": ingredient_id,
                "estimated_price_egp": round(float(median_price), 2),
                "freshness": PriceFreshness.ESTIMATED.value,
                "methodology": f"Category median across {len(prices)} products in '{ing['category']}'",
                "is_verified": False,
            }

    def get_price_history(self, product_id: str) -> Dict[str, Any]:
        """Return real historical price observations without generating artificial series."""
        records: List[Dict[str, Any]] = []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            prod = conn.execute(
                """SELECT p.product_id, p.product_name, p.product_name_ar, p.package_size,
                          p.package_unit, p.store_id, s.store_name, p.price_egp, p.collection_date
                   FROM products p LEFT JOIN stores s ON p.store_id = s.store_id
                   WHERE p.product_id = ?""",
                (product_id,),
            ).fetchone()

            for r in conn.execute(
                """SELECT price_egp, collection_date, source_id
                   FROM product_price_history WHERE product_id = ? ORDER BY collection_date ASC""",
                (product_id,),
            ).fetchall():
                records.append({
                    "price_egp": float(r["price_egp"]),
                    "observed_at": r["collection_date"],
                    "source": r["source_id"] or "dataset",
                })

            for r in conn.execute(
                """SELECT price_egp, observed_at, source_type
                   FROM price_observations WHERE canonical_product_id = ? ORDER BY observed_at ASC""",
                (product_id,),
            ).fetchall():
                records.append({
                    "price_egp": float(r["price_egp"]),
                    "observed_at": r["observed_at"],
                    "source": r["source_type"],
                })

        # Deduplicate identical (observed_at, price_egp)
        dedup: List[Dict[str, Any]] = []
        seen = set()
        for rec in sorted(records, key=lambda x: str(x["observed_at"])):
            k = (rec["observed_at"], rec["price_egp"])
            if k not in seen:
                seen.add(k)
                dedup.append(rec)

        return {
            "product_id": product_id,
            "product_name": prod["product_name"] if prod else product_id,
            "product_name_ar": prod["product_name_ar"] if prod else None,
            "store_name": prod["store_name"] if prod else None,
            "package_size": prod["package_size"] if prod else None,
            "package_unit": prod["package_unit"] if prod else None,
            "observation_count": len(dedup),
            "insufficient_history": len(dedup) < 2,
            "history": dedup,
        }

    def import_csv_prices(self, csv_text: str, source_reference: str = "admin_csv") -> Dict[str, Any]:
        """Validate and import verified price observations from CSV without overwriting history."""
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        required = {"store_id", "product_name", "package_size", "package_unit", "price_egp"}
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"CSV must contain columns: {sorted(required)}")

        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        duplicates = 0
        errors: List[Dict[str, Any]] = []

        with sqlite3.connect(str(self.db_path)) as conn:
            for idx, row in enumerate(reader, start=2):
                try:
                    price = float(row["price_egp"])
                    size = float(row["package_size"])
                    if price <= 0 or size <= 0:
                        raise ValueError("price_egp and package_size must be positive")
                    store_id = row["store_id"].strip()
                    prod_name = row["product_name"].strip()
                    if not store_id or not prod_name:
                        raise ValueError("store_id and product_name cannot be empty")
                    observed_at = (row.get("observed_at") or now_iso).strip()

                    cur = conn.execute(
                        """INSERT OR IGNORE INTO price_observations (
                            canonical_product_id, provider_product_id, provider_name, store_id,
                            ingredient_id, product_name, product_name_ar, brand, barcode,
                            package_size, package_unit, price_egp, availability,
                            source_type, source_reference, observed_at, last_verified_at,
                            collected_at, validity_status, confidence_score, confidence_factors
                        ) VALUES (?, ?, 'manual_verified', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual_verified', ?, ?, ?, ?, 'valid', 0.92, ?)""",
                        (
                            row.get("product_id"),
                            row.get("product_id"),
                            store_id,
                            row.get("ingredient_id"),
                            prod_name,
                            row.get("product_name_ar"),
                            row.get("brand"),
                            row.get("barcode"),
                            size,
                            row["package_unit"].strip(),
                            price,
                            row.get("availability", "in_stock").strip(),
                            source_reference,
                            observed_at,
                            now_iso,
                            now_iso,
                            json.dumps(["manual_csv_import"]),
                        ),
                    )
                    if cur.rowcount > 0:
                        inserted += 1
                    else:
                        duplicates += 1
                except Exception as exc:
                    errors.append({"row": idx, "error": str(exc)})
            conn.commit()

        # Invalidate manual provider cache
        for p in self.providers:
            p._cache.clear()

        return {"inserted": inserted, "duplicates_skipped": duplicates, "invalid_rows": errors}

    def submit_user_report(self, data: Dict[str, Any], fingerprint: str = "anonymous") -> Dict[str, Any]:
        """Store user-submitted price observation as 'pending' (never auto-verified)."""
        price = float(data["reported_price_egp"])
        if price <= 0 or price > 50000:
            raise ValueError("Reported price must be between 0 and 50,000 EGP")

        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.execute(
                """INSERT INTO user_price_reports (
                    product_id, ingredient_id, store_id, product_name,
                    package_size, package_unit, reported_price_egp, availability,
                    observed_date, notes, reporter_fingerprint, moderation_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
                (
                    data.get("product_id"),
                    data.get("ingredient_id"),
                    data["store_id"],
                    data["product_name"],
                    data.get("package_size"),
                    data.get("package_unit"),
                    price,
                    data.get("availability", "in_stock"),
                    data.get("observed_date") or now_iso[:10],
                    data.get("notes"),
                    fingerprint,
                    now_iso,
                ),
            )
            conn.commit()
            report_id = cur.lastrowid

        return {
            "report_id": report_id,
            "moderation_status": "pending",
            "is_verified": False,
            "message": "Report submitted for moderation. Pending reports are not treated as verified store prices.",
        }

    def _get_user_reports(
        self, ingredient_id: Optional[str] = None, store_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM user_price_reports WHERE moderation_status != 'rejected'"
        params: List[Any] = []
        if ingredient_id:
            sql += " AND ingredient_id = ?"
            params.append(ingredient_id)
        if store_id:
            sql += " AND store_id = ?"
            params.append(store_id)
        sql += " ORDER BY created_at DESC LIMIT 10"
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def moderate_user_report(self, report_id: int, decision: str) -> Dict[str, Any]:
        """Approve or reject a user-submitted report; approved reports create a verified observation."""
        if decision not in ("approved", "rejected"):
            raise ValueError("Decision must be 'approved' or 'rejected'")
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rep = conn.execute("SELECT * FROM user_price_reports WHERE report_id = ?", (report_id,)).fetchone()
            if not rep:
                raise ValueError(f"Report {report_id} not found")
            conn.execute(
                "UPDATE user_price_reports SET moderation_status = ? WHERE report_id = ?",
                (decision, report_id),
            )
            if decision == "approved":
                conn.execute(
                    """INSERT OR IGNORE INTO price_observations (
                        canonical_product_id, provider_product_id, provider_name, store_id,
                        ingredient_id, product_name, package_size, package_unit, price_egp,
                        availability, source_type, source_reference, observed_at,
                        last_verified_at, collected_at, validity_status, confidence_score, confidence_factors
                    ) VALUES (?, ?, 'manual_verified', ?, ?, ?, ?, ?, ?, ?, 'moderated_user_report', ?, ?, ?, ?, 'valid', 0.80, ?)""",
                    (
                        rep["product_id"],
                        rep["product_id"],
                        rep["store_id"],
                        rep["ingredient_id"],
                        rep["product_name"],
                        rep["package_size"] or 1.0,
                        rep["package_unit"] or "unit",
                        rep["reported_price_egp"],
                        rep["availability"],
                        f"report:{report_id}",
                        rep["observed_date"],
                        now_iso,
                        now_iso,
                        json.dumps(["moderated_user_report"]),
                    ),
                )
            conn.commit()
        for p in self.providers:
            p._cache.clear()
        return {"report_id": report_id, "moderation_status": decision}

    # --- Price Alerts ---
    def create_alert(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            cur = conn.execute(
                """INSERT INTO price_alerts (
                    ingredient_id, product_id, product_name, target_price_egp,
                    preferred_store_id, notification_channel, is_active, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                (
                    payload.get("ingredient_id"),
                    payload.get("product_id"),
                    payload["product_name"],
                    float(payload["target_price_egp"]),
                    payload.get("preferred_store_id"),
                    payload.get("notification_channel", "in_app"),
                    now_iso,
                ),
            )
            conn.commit()
            return {"alert_id": cur.lastrowid, "status": "active", "created_at": now_iso}

    def list_and_evaluate_alerts(self) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            alerts = [dict(r) for r in conn.execute("SELECT * FROM price_alerts WHERE is_active = 1 ORDER BY alert_id DESC").fetchall()]
            for a in alerts:
                sql = "SELECT product_id, product_name, price_egp, store_id FROM products WHERE price_egp > 0"
                params: List[Any] = []
                if a["ingredient_id"]:
                    sql += " AND ingredient_id = ?"
                    params.append(a["ingredient_id"])
                elif a["product_id"]:
                    sql += " AND product_id = ?"
                    params.append(a["product_id"])
                else:
                    sql += " AND product_name LIKE ?"
                    params.append(f"%{a['product_name']}%")
                if a["preferred_store_id"]:
                    sql += " AND store_id = ?"
                    params.append(a["preferred_store_id"])
                sql += " ORDER BY price_egp ASC LIMIT 1"
                best = conn.execute(sql, params).fetchone()
                if best and float(best["price_egp"]) <= float(a["target_price_egp"]):
                    a["triggered"] = True
                    a["matched_price_egp"] = float(best["price_egp"])
                    a["matched_store_id"] = best["store_id"]
                    conn.execute(
                        "UPDATE price_alerts SET last_evaluated_at = ?, last_triggered_price = ? WHERE alert_id = ?",
                        (now_iso, float(best["price_egp"]), a["alert_id"]),
                    )
                else:
                    a["triggered"] = False
                    a["matched_price_egp"] = float(best["price_egp"]) if best else None
                    a["matched_store_id"] = best["store_id"] if best else None
            conn.commit()
        return alerts
