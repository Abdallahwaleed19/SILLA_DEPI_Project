"""
backend/services/shopping_planner.py
====================================
SILLA Smart Shopping Planner Service.

Transforms static grocery price comparison into a transparent shopping & budget
optimization engine:
1. Arabic/English partial product search with unit-price normalization
2. Explicit price status classification (verified_price, recently_updated, estimated_price, unavailable)
3. Incomplete-data-safe budget management (never treats missing prices as zero)
4. Coverage-aware multi-store basket comparison
5. Unit-compatible & safety-guarded product alternatives
6. Google OR-Tools multi-store shopping optimization (Single Store, Multi-Store, Budget-Optimized)
7. Honest Price Insights & real historical observation lookups
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from ortools.linear_solver import pywraplp
except ImportError:
    pywraplp = None

from backend.config import DB_PATH
from backend.services.db_migrations import ensure_extended_schema
from backend.services.price_intelligence import PriceIntelligenceService, classify_freshness
from backend.services.product_matcher import ProductMatchingEngine, normalize_text, unit_family


def compute_unit_price(
    price_egp: Optional[float],
    package_size: Optional[float],
    package_unit: Optional[str],
) -> Dict[str, Any]:
    """
    Normalize a product's price into comparable unit prices:
    - Mass (g, kg, mg) -> EGP/kg & EGP/100g
    - Volume (ml, l, liter) -> EGP/L & EGP/100ml
    - Count (piece, bunch, pack, unit) -> EGP/unit
    """
    family = unit_family(package_unit)
    if price_egp is None or price_egp <= 0 or not package_size or package_size <= 0:
        return {
            "unit_family": family,
            "normalized_unit_price": None,
            "normalized_unit_label": None,
            "secondary_unit_price": None,
            "secondary_unit_label": None,
        }

    u = (package_unit or "unit").strip().lower()
    if family == "mass":
        grams = package_size * 1000.0 if u == "kg" else (package_size / 1000.0 if u == "mg" else package_size)
        if grams <= 0:
            return {"unit_family": family, "normalized_unit_price": None, "normalized_unit_label": None, "secondary_unit_price": None, "secondary_unit_label": None}
        per_kg = round((price_egp / grams) * 1000.0, 2)
        per_100g = round((price_egp / grams) * 100.0, 2)
        return {
            "unit_family": "mass",
            "normalized_unit_price": per_kg,
            "normalized_unit_label": "EGP/kg",
            "secondary_unit_price": per_100g,
            "secondary_unit_label": "EGP/100g",
        }

    if family == "volume":
        ml = package_size * 1000.0 if u in {"l", "liter"} else package_size
        if ml <= 0:
            return {"unit_family": family, "normalized_unit_price": None, "normalized_unit_label": None, "secondary_unit_price": None, "secondary_unit_label": None}
        per_l = round((price_egp / ml) * 1000.0, 2)
        per_100ml = round((price_egp / ml) * 100.0, 2)
        return {
            "unit_family": "volume",
            "normalized_unit_price": per_l,
            "normalized_unit_label": "EGP/L",
            "secondary_unit_price": per_100ml,
            "secondary_unit_label": "EGP/100ml",
        }

    per_unit = round(price_egp / package_size, 2)
    return {
        "unit_family": "count",
        "normalized_unit_price": per_unit,
        "normalized_unit_label": "EGP/unit",
        "secondary_unit_price": None,
        "secondary_unit_label": None,
    }


def classify_price_status(
    price_egp: Optional[float],
    availability: Optional[str] = "in_stock",
    source_type: Optional[str] = None,
    observed_at: Optional[str] = None,
    last_verified_at: Optional[str] = None,
    is_manual_estimate: bool = False,
) -> Dict[str, Any]:
    """
    Classify a price into one of four transparent statuses:
    - verified_price: traceable verified source
    - recently_updated: collected recently from an identified catalog/source
    - estimated_price: manual estimate or aging/stale fallback (not confirmed current)
    - unavailable: missing price or out_of_stock
    """
    avail = (availability or "in_stock").strip().lower()
    if price_egp is None or price_egp <= 0 or avail == "out_of_stock":
        return {
            "price_status": "unavailable",
            "freshness_label": "unavailable",
            "is_confirmed": False,
            "confidence_note": "No reliable price or item is currently out of stock.",
        }

    if is_manual_estimate or source_type == "estimated":
        return {
            "price_status": "estimated_price",
            "freshness_label": "estimated",
            "is_confirmed": False,
            "confidence_note": "User-entered or estimated value; not confirmed as live store price.",
        }

    freshness_enum, _, _ = classify_freshness(
        observed_at=observed_at,
        source_type=source_type or "listed_supermarket_catalog",
        availability=avail,
    )
    freshness = freshness_enum.value

    if last_verified_at or source_type in {"official_api", "verified_manual"}:
        if freshness in {"live_verified", "recently_observed"}:
            return {
                "price_status": "verified_price",
                "freshness_label": freshness,
                "is_confirmed": True,
                "confidence_note": "Supported by a verified price observation.",
            }

    if freshness in {"live_verified", "recently_observed"}:
        return {
            "price_status": "recently_updated",
            "freshness_label": freshness,
            "is_confirmed": True,
            "confidence_note": "Recently recorded in supermarket catalog dataset.",
        }

    return {
        "price_status": "estimated_price",
        "freshness_label": freshness,
        "is_confirmed": False,
        "confidence_note": f"Observation is {freshness}; treat as an estimate until re-verified.",
    }


class SmartShoppingPlannerService:
    """Orchestrates product search, unit pricing, store comparison, alternatives, and OR-Tools split."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)
        ensure_extended_schema(self.db_path)
        self.price_svc = PriceIntelligenceService(self.db_path)
        self.matcher = ProductMatchingEngine(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def search_products(
        self,
        query: str = "",
        store_id: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """Partial Arabic & English product search enriched with unit prices and price status."""
        q_norm = normalize_text(query)
        q_tokens = [t for t in q_norm.split() if t]

        with self._connect() as conn:
            sql = """
                SELECT p.*, s.store_name, i.canonical_name_en, i.canonical_name_ar
                FROM products p
                LEFT JOIN stores s ON p.store_id = s.store_id
                LEFT JOIN ingredients i ON p.ingredient_id = i.ingredient_id
                WHERE 1=1
            """
            params: List[Any] = []
            if store_id:
                sql += " AND p.store_id = ?"
                params.append(store_id)
            if category and category.lower() != "all":
                sql += " AND LOWER(p.category) = ?"
                params.append(category.lower())

            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

        results: List[Tuple[int, Dict[str, Any]]] = []
        for row in rows:
            haystack = normalize_text(
                f"{row.get('product_name', '')} {row.get('product_name_ar', '')} "
                f"{row.get('brand', '')} {row.get('category', '')} "
                f"{row.get('canonical_name_en', '')} {row.get('canonical_name_ar', '')}"
            )
            if q_tokens:
                if not all(tok in haystack for tok in q_tokens):
                    # Allow partial match if at least one token matches strongly
                    hits = sum(1 for tok in q_tokens if tok in haystack)
                    if hits == 0:
                        continue
                    score = hits * 10
                else:
                    score = 100 + (20 if q_norm in haystack else 0)
            else:
                score = 50

            unit_info = compute_unit_price(
                row.get("price_egp"), row.get("package_size"), row.get("package_unit")
            )
            status_info = classify_price_status(
                price_egp=row.get("price_egp"),
                availability=row.get("availability"),
                source_type=row.get("price_source_type"),
                observed_at=row.get("collection_date"),
            )
            enriched = {
                **row,
                **unit_info,
                **status_info,
            }
            results.append((score, enriched))

        results.sort(key=lambda x: (-x[0], x[1].get("normalized_unit_price") or 1e9))
        return [item for _, item in results[:limit]]

    def _load_catalog_and_stores(self) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        with self._connect() as conn:
            stores = [dict(r) for r in conn.execute("SELECT * FROM stores ORDER BY store_id").fetchall()]
            products = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT p.*, s.store_name
                    FROM products p
                    LEFT JOIN stores s ON p.store_id = s.store_id
                    """
                ).fetchall()
            ]
        prod_by_id = {p["product_id"]: p for p in products}
        return prod_by_id, products, stores

    def _find_store_offer_for_item(
        self,
        item: Dict[str, Any],
        store_products: List[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """
        Find the best compatible product in a specific store for a shopping list item.
        Respects unit family compatibility and safety guards.
        """
        pid = item.get("product_id")
        if pid:
            for sp in store_products:
                if sp["product_id"] == pid:
                    return sp

        ing_id = item.get("ingredient_id")
        item_family = unit_family(item.get("package_unit")) if item.get("package_unit") else None
        q_norm = normalize_text(item.get("name") or item.get("product_name") or "")

        candidates: List[Dict[str, Any]] = []
        if ing_id:
            for sp in store_products:
                if sp.get("ingredient_id") != ing_id:
                    continue
                if item_family and unit_family(sp.get("package_unit")) != item_family:
                    continue
                if q_norm and self.matcher._has_safety_conflict(q_norm, normalize_text(sp.get("product_name"))):
                    continue
                candidates.append(sp)

        if not candidates and q_norm:
            # Fuzzy fallback within store_products
            q_tokens = set(q_norm.split())
            for sp in store_products:
                if item_family and unit_family(sp.get("package_unit")) != item_family:
                    continue
                sp_norm = normalize_text(f"{sp.get('product_name', '')} {sp.get('product_name_ar', '')}")
                if self.matcher._has_safety_conflict(q_norm, sp_norm):
                    continue
                overlap = len(q_tokens & set(sp_norm.split()))
                if overlap >= max(1, min(2, len(q_tokens))):
                    candidates.append(sp)

        if not candidates:
            return None

        # Prefer closest package size and lowest normalized unit price
        target_size = float(item.get("package_size") or 0)
        def rank_key(c: Dict[str, Any]) -> Tuple[float, float]:
            u = compute_unit_price(c.get("price_egp"), c.get("package_size"), c.get("package_unit"))
            size_diff = abs((c.get("package_size") or 0) - target_size) if target_size > 0 else 0.0
            return (u.get("normalized_unit_price") or 1e9, size_diff)

        candidates.sort(key=rank_key)
        return candidates[0]

    def _find_alternatives(
        self,
        resolved_item: Dict[str, Any],
        all_products: List[Dict[str, Any]],
        max_alts: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Recommend cheaper, unit-compatible, safety-checked alternatives across stores/brands/sizes.
        """
        orig_unit_price = resolved_item.get("normalized_unit_price")
        orig_family = resolved_item.get("unit_family")
        orig_pid = resolved_item.get("product_id")
        ing_id = resolved_item.get("ingredient_id")
        orig_cat = (resolved_item.get("category") or "").lower()
        orig_norm = normalize_text(resolved_item.get("name") or "")
        orig_price = resolved_item.get("unit_price_egp")

        if not ing_id and not orig_cat:
            return []

        alts: List[Dict[str, Any]] = []
        for cand in all_products:
            if cand["product_id"] == orig_pid:
                continue
            c_price = cand.get("price_egp")
            if c_price is None or c_price <= 0 or (cand.get("availability") or "").lower() == "out_of_stock":
                continue

            # Must match ingredient_id (or same category + token overlap)
            same_ing = bool(ing_id and cand.get("ingredient_id") == ing_id)
            same_cat = bool(orig_cat and (cand.get("category") or "").lower() == orig_cat)
            if not same_ing and not same_cat:
                continue

            c_norm = normalize_text(f"{cand.get('product_name', '')} {cand.get('product_name_ar', '')}")
            if not same_ing:
                overlap = len(set(orig_norm.split()) & set(c_norm.split()))
                if overlap == 0:
                    continue

            if self.matcher._has_safety_conflict(orig_norm, c_norm):
                continue

            c_unit = compute_unit_price(c_price, cand.get("package_size"), cand.get("package_unit"))
            if orig_family and c_unit["unit_family"] != orig_family:
                continue

            c_unit_price = c_unit.get("normalized_unit_price")
            if orig_unit_price and c_unit_price and c_unit_price >= orig_unit_price:
                continue

            qty = float(resolved_item.get("quantity") or 1.0)
            est_savings_unit_pct = (
                round(((orig_unit_price - c_unit_price) / orig_unit_price) * 100, 1)
                if orig_unit_price and c_unit_price
                else None
            )
            est_savings_egp = (
                round((orig_price - c_price) * qty, 2)
                if orig_price and orig_price > c_price
                else round(((orig_unit_price - c_unit_price) / 1000.0) * (resolved_item.get("package_size") or 100) * qty, 2)
                if orig_unit_price and c_unit_price
                else 0.0
            )

            reason_parts = []
            if same_ing:
                reason_parts.append("Same canonical ingredient")
            else:
                reason_parts.append(f"Compatible {cand.get('category')} item")
            if cand.get("brand") != resolved_item.get("brand"):
                reason_parts.append(f"alternative brand ({cand.get('brand') or 'Store Brand'})")
            if cand.get("package_size") != resolved_item.get("package_size"):
                reason_parts.append(f"pack size {cand.get('package_size')}{cand.get('package_unit')}")
            if est_savings_unit_pct:
                reason_parts.append(f"{est_savings_unit_pct}% lower {c_unit['normalized_unit_label']}")

            alts.append({
                "original_product_id": orig_pid,
                "original_name": resolved_item.get("name"),
                "original_unit_price": orig_unit_price,
                "alternative_product_id": cand["product_id"],
                "alternative_name": cand["product_name"],
                "alternative_name_ar": cand.get("product_name_ar"),
                "alternative_brand": cand.get("brand"),
                "alternative_store_id": cand["store_id"],
                "alternative_store_name": cand.get("store_name"),
                "alternative_package_size": cand.get("package_size"),
                "alternative_package_unit": cand.get("package_unit"),
                "alternative_price_egp": round(c_price, 2),
                "alternative_unit_price": c_unit_price,
                "unit_price_label": c_unit["normalized_unit_label"],
                "estimated_savings_egp": max(0.0, est_savings_egp),
                "unit_savings_pct": est_savings_unit_pct,
                "compatibility_explanation": "; ".join(reason_parts),
            })

        alts.sort(key=lambda a: (-(a.get("unit_savings_pct") or 0), a.get("alternative_price_egp") or 1e9))
        return alts[:max_alts]

    def _solve_multi_store_ortools(
        self,
        priced_items_offers: List[Dict[str, Any]],
        stores: List[Dict[str, Any]],
        max_stores: int,
        transport_cost_egp: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Use Google OR-Tools CBC MILP to assign each available item to a store,
        minimizing total product cost + optional user-provided transport cost per extra store,
        subject to max_stores.
        """
        if not priced_items_offers:
            return {
                "feasible": False,
                "reason": "No priced items available for multi-store optimization.",
                "assignments": [],
                "stores_used": [],
                "product_cost_egp": 0.0,
                "transport_cost_egp": 0.0,
                "total_cost_egp": 0.0,
            }

        solver = pywraplp.Solver.CreateSolver("CBC") if pywraplp is not None else None
        if solver is None:
            # Exact combinatorial fallback when OR-Tools is unavailable in local dev env
            from itertools import combinations
            candidate_sids = sorted({sid for e in priced_items_offers for sid in e["store_offers"]})
            eff_max = max(1, int(max_stores))
            best_plan = None
            for k in range(1, min(eff_max, len(candidate_sids)) + 1):
                for combo in combinations(candidate_sids, k):
                    combo_set = set(combo)
                    prod_cost = 0.0
                    assigns = []
                    covered = True
                    for entry in priced_items_offers:
                        avail_in_combo = [(sid, c) for sid, c in entry["store_offers"].items() if sid in combo_set]
                        if not avail_in_combo:
                            covered = False
                            break
                        best_sid, best_c = min(avail_in_combo, key=lambda x: x[1])
                        prod_cost += float(best_c)
                        assigns.append({
                            "item_name": entry["item"]["name"],
                            "store_id": best_sid,
                            "store_name": next((s["store_name"] for s in stores if s["store_id"] == best_sid), best_sid),
                            "cost_egp": round(float(best_c), 2),
                            "product_name": entry["offer_details"][best_sid]["product_name"],
                        })
                    if covered:
                        used_sids = sorted({a["store_id"] for a in assigns})
                        extra = max(0, len(used_sids) - 1)
                        t_cost = round(extra * float(transport_cost_egp), 2) if transport_cost_egp > 0 else 0.0
                        tot = round(prod_cost + t_cost, 2)
                        if best_plan is None or tot < best_plan["total_cost_egp"]:
                            best_plan = {
                                "feasible": True,
                                "reason": f"Distributed across {len(used_sids)} store(s) to minimize product cost.",
                                "assignments": assigns,
                                "stores_used": [
                                    {"store_id": sid, "store_name": next((s["store_name"] for s in stores if s["store_id"] == sid), sid)}
                                    for sid in used_sids
                                ],
                                "product_cost_egp": round(prod_cost, 2),
                                "transport_cost_egp": t_cost,
                                "total_cost_egp": tot,
                            }
            if best_plan:
                return best_plan
            return {
                "feasible": False,
                "reason": f"Cannot cover all priced items within {eff_max} store(s).",
                "assignments": [],
                "stores_used": [],
                "product_cost_egp": 0.0,
                "transport_cost_egp": 0.0,
                "total_cost_egp": 0.0,
            }

        store_ids = [s["store_id"] for s in stores]
        store_names = {s["store_id"]: s["store_name"] for s in stores}
        y = {sid: solver.BoolVar(f"use_{sid}") for sid in store_ids}
        x: Dict[Tuple[int, str], Any] = {}

        optimizable_indices = []
        for idx, entry in enumerate(priced_items_offers):
            offers = entry["store_offers"]
            if not offers:
                continue
            optimizable_indices.append(idx)
            for sid in offers:
                x[(idx, sid)] = solver.BoolVar(f"x_{idx}_{sid}")
                solver.Add(x[(idx, sid)] <= y[sid])
            solver.Add(sum(x[(idx, sid)] for sid in offers) == 1)

        if not optimizable_indices:
            return {
                "feasible": False,
                "reason": "Insufficient store offer data for optimization.",
                "assignments": [],
                "stores_used": [],
                "product_cost_egp": 0.0,
                "transport_cost_egp": 0.0,
                "total_cost_egp": 0.0,
            }

        # Enforce max_stores (if at least 1 store can cover all optimizable items; otherwise relax to min needed)
        eff_max_stores = max(1, int(max_stores))
        solver.Add(sum(y[sid] for sid in store_ids) <= eff_max_stores)

        obj = solver.Objective()
        for idx in optimizable_indices:
            for sid, cost in priced_items_offers[idx]["store_offers"].items():
                obj.SetCoefficient(x[(idx, sid)], float(cost))
        if transport_cost_egp > 0:
            for sid in store_ids:
                obj.SetCoefficient(y[sid], float(transport_cost_egp))
        obj.SetMinimization()

        status = solver.Solve()
        if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return {
                "feasible": False,
                "reason": f"Cannot cover all priced items within {eff_max_stores} store(s). Increase max stores or use single-store partial coverage.",
                "assignments": [],
                "stores_used": [],
                "product_cost_egp": 0.0,
                "transport_cost_egp": 0.0,
                "total_cost_egp": 0.0,
            }

        assignments = []
        used_set = set()
        product_cost = 0.0
        for idx in optimizable_indices:
            entry = priced_items_offers[idx]
            for sid, cost in entry["store_offers"].items():
                if x[(idx, sid)].solution_value() > 0.5:
                    used_set.add(sid)
                    product_cost += float(cost)
                    assignments.append({
                        "item_name": entry["item"]["name"],
                        "store_id": sid,
                        "store_name": store_names.get(sid, sid),
                        "cost_egp": round(float(cost), 2),
                        "product_name": entry["offer_details"][sid]["product_name"],
                    })
                    break

        extra_visits = max(0, len(used_set) - 1)
        total_transport = round(extra_visits * float(transport_cost_egp), 2) if transport_cost_egp > 0 else 0.0
        return {
            "feasible": True,
            "reason": (
                f"Distributed across {len(used_set)} store(s) to minimize product cost."
                + (
                    f" Includes user-provided {total_transport} EGP transport cost."
                    if transport_cost_egp > 0
                    else " Theoretical product-cost optimization (no transportation cost provided)."
                )
            ),
            "assignments": assignments,
            "stores_used": [{"store_id": sid, "store_name": store_names.get(sid, sid)} for sid in sorted(used_set)],
            "product_cost_egp": round(product_cost, 2),
            "transport_cost_egp": total_transport,
            "total_cost_egp": round(product_cost + total_transport, 2),
        }

    def evaluate_shopping_list(
        self,
        items: List[Dict[str, Any]],
        budget_egp: Optional[float] = None,
        max_stores: int = 2,
        single_store_only: bool = False,
        transport_cost_egp: float = 0.0,
    ) -> Dict[str, Any]:
        """Full evaluation of a shopping list: overview, store comparison, alternatives, 3 strategies, price insights."""
        if not items:
            return {
                "overview": {
                    "budget_egp": budget_egp,
                    "confirmed_subtotal_egp": 0.0,
                    "estimated_subtotal_egp": 0.0,
                    "known_total_egp": 0.0,
                    "remaining_budget_egp": budget_egp if budget_egp is not None else None,
                    "budget_utilization_pct": 0.0,
                    "total_items": 0,
                    "confirmed_priced_items": 0,
                    "estimated_priced_items": 0,
                    "unpriced_items": 0,
                    "is_incomplete_total": False,
                    "budget_status": "empty",
                    "estimated_cost_range": None,
                    "cost_by_category": [],
                    "potential_savings_egp": 0.0,
                },
                "items": [],
                "store_comparison": [],
                "alternatives": [],
                "optimization": {
                    "single_store": None,
                    "multi_store": None,
                    "budget_optimized": None,
                },
                "price_insights": {
                    "unavailable_items": [],
                    "outdated_items": [],
                    "estimated_items": [],
                    "history_items": [],
                },
            }

        prod_by_id, all_products, stores = self._load_catalog_and_stores()
        products_by_store: Dict[str, List[Dict[str, Any]]] = {s["store_id"]: [] for s in stores}
        for p in all_products:
            products_by_store.setdefault(p["store_id"], []).append(p)

        resolved_items: List[Dict[str, Any]] = []
        confirmed_subtotal = 0.0
        estimated_subtotal = 0.0
        confirmed_count = 0
        estimated_count = 0
        unpriced_count = 0
        cost_by_cat: Dict[str, float] = {}
        all_alternatives: List[Dict[str, Any]] = []
        optimizable_entries: List[Dict[str, Any]] = []

        unavailable_insights = []
        outdated_insights = []
        estimated_insights = []
        history_insights = []

        for idx, raw in enumerate(items):
            qty = max(0.01, float(raw.get("quantity") or 1.0))
            pid = raw.get("product_id")
            cat_prod = prod_by_id.get(pid) if pid else None

            if cat_prod:
                unit_price_egp = cat_prod.get("price_egp")
                pkg_size = raw.get("package_size") or cat_prod.get("package_size")
                pkg_unit = raw.get("package_unit") or cat_prod.get("package_unit")
                name = cat_prod.get("product_name")
                name_ar = cat_prod.get("product_name_ar")
                brand = cat_prod.get("brand")
                category = cat_prod.get("category") or "Other"
                ing_id = cat_prod.get("ingredient_id")
                store_id = cat_prod.get("store_id")
                store_name = cat_prod.get("store_name")
                status_info = classify_price_status(
                    price_egp=unit_price_egp,
                    availability=cat_prod.get("availability"),
                    source_type=cat_prod.get("price_source_type"),
                    observed_at=cat_prod.get("collection_date"),
                )
            else:
                manual_price = raw.get("manual_price_egp")
                unit_price_egp = float(manual_price) if manual_price and float(manual_price) > 0 else None
                pkg_size = raw.get("package_size")
                pkg_unit = raw.get("package_unit") or "unit"
                name = raw.get("name") or raw.get("custom_name") or f"Custom Item {idx + 1}"
                name_ar = raw.get("name_ar") or name
                brand = raw.get("brand")
                category = raw.get("category") or "Custom"
                ing_id = raw.get("ingredient_id")
                store_id = None
                store_name = None
                status_info = classify_price_status(
                    price_egp=unit_price_egp,
                    availability="in_stock" if unit_price_egp else "unavailable",
                    is_manual_estimate=bool(unit_price_egp),
                )

            unit_info = compute_unit_price(unit_price_egp, pkg_size, pkg_unit)
            line_total = round(unit_price_egp * qty, 2) if unit_price_egp and status_info["price_status"] != "unavailable" else None

            if status_info["price_status"] in {"verified_price", "recently_updated"} and line_total is not None:
                confirmed_subtotal += line_total
                confirmed_count += 1
                cost_by_cat[category] = round(cost_by_cat.get(category, 0.0) + line_total, 2)
            elif status_info["price_status"] == "estimated_price" and line_total is not None:
                estimated_subtotal += line_total
                estimated_count += 1
                cost_by_cat[category] = round(cost_by_cat.get(category, 0.0) + line_total, 2)
                estimated_insights.append({"name": name, "price_egp": unit_price_egp, "note": status_info["confidence_note"]})
            else:
                unpriced_count += 1
                unavailable_insights.append({"name": name, "reason": status_info["confidence_note"]})

            if status_info["freshness_label"] in {"aging", "stale"}:
                outdated_insights.append({"name": name, "freshness": status_info["freshness_label"], "observed_at": cat_prod.get("collection_date") if cat_prod else None})

            if pid:
                hist = self.price_svc.get_price_history(pid)
                if hist.get("has_sufficient_history"):
                    history_insights.append({
                        "product_id": pid,
                        "name": name,
                        "observations": hist["observations"][:10],
                    })

            resolved = {
                "item_key": raw.get("item_key") or f"item-{idx}",
                "product_id": pid,
                "ingredient_id": ing_id,
                "name": name,
                "name_ar": name_ar,
                "brand": brand,
                "category": category,
                "package_size": pkg_size,
                "package_unit": pkg_unit,
                "quantity": qty,
                "store_id": store_id,
                "store_name": store_name,
                "unit_price_egp": round(unit_price_egp, 2) if unit_price_egp is not None else None,
                "total_price_egp": line_total,
                "is_custom": not bool(cat_prod),
                **unit_info,
                **status_info,
            }
            resolved_items.append(resolved)

            # Find compatible alternatives
            alts = self._find_alternatives(resolved, all_products, max_alts=3)
            all_alternatives.extend(alts)

            # Collect store-level offers for OR-Tools
            store_offers: Dict[str, float] = {}
            offer_details: Dict[str, Dict[str, Any]] = {}
            for s in stores:
                sid = s["store_id"]
                offer = self._find_store_offer_for_item(resolved, products_by_store.get(sid, []))
                if offer and offer.get("price_egp") and offer["price_egp"] > 0 and (offer.get("availability") or "").lower() != "out_of_stock":
                    store_offers[sid] = round(float(offer["price_egp"]) * qty, 2)
                    offer_details[sid] = offer
            if store_offers:
                optimizable_entries.append({
                    "item": resolved,
                    "store_offers": store_offers,
                    "offer_details": offer_details,
                })

        # Smart Store Comparison
        store_comparisons = []
        total_req = len(resolved_items)
        for s in stores:
            sid = s["store_id"]
            s_prods = products_by_store.get(sid, [])
            matching = 0
            verified = 0
            recently_updated = 0
            estimated = 0
            unavailable = 0
            known_sub = 0.0
            missing_names = []

            for r_item in resolved_items:
                offer = self._find_store_offer_for_item(r_item, s_prods)
                if not offer:
                    unavailable += 1
                    missing_names.append(r_item["name"])
                    continue
                st = classify_price_status(
                    price_egp=offer.get("price_egp"),
                    availability=offer.get("availability"),
                    source_type=offer.get("price_source_type"),
                    observed_at=offer.get("collection_date"),
                )
                if st["price_status"] == "unavailable":
                    unavailable += 1
                    missing_names.append(r_item["name"])
                    continue
                matching += 1
                known_sub += float(offer["price_egp"]) * r_item["quantity"]
                if st["price_status"] == "verified_price":
                    verified += 1
                elif st["price_status"] == "recently_updated":
                    recently_updated += 1
                else:
                    estimated += 1

            coverage_pct = round((matching / total_req) * 100, 1) if total_req else 0.0
            is_complete = (matching == total_req) and total_req > 0
            reliability = round(((verified + recently_updated * 0.85 + estimated * 0.5) / max(1, matching)) * 100, 1) if matching else 0.0
            store_comparisons.append({
                "store_id": sid,
                "store_name": s["store_name"],
                "matching_products": matching,
                "verified_prices": verified,
                "recently_updated_prices": recently_updated,
                "estimated_prices": estimated,
                "unavailable_products": unavailable,
                "coverage_pct": coverage_pct,
                "is_complete_basket": is_complete,
                "known_subtotal_egp": round(known_sub, 2) if matching > 0 else None,
                "reliability_pct": reliability,
                "freshness_status": "recently_updated" if recently_updated > 0 else ("verified" if verified > 0 else "unavailable"),
                "missing_items": missing_names,
            })

        # Rank complete baskets first, then higher coverage, then lowest known subtotal
        store_comparisons.sort(
            key=lambda sc: (
                0 if sc["is_complete_basket"] else 1,
                -sc["coverage_pct"],
                sc["known_subtotal_egp"] if sc["known_subtotal_egp"] is not None else 1e9,
            )
        )

        # Deduplicate & rank alternatives by savings
        seen_alts = set()
        unique_alts = []
        for a in sorted(all_alternatives, key=lambda x: -x.get("estimated_savings_egp", 0)):
            k = (a["original_product_id"] or a["original_name"], a["alternative_product_id"])
            if k not in seen_alts:
                seen_alts.add(k)
                unique_alts.append(a)

        # Potential savings from top alternative per original item
        best_alt_by_orig: Dict[str, Dict[str, Any]] = {}
        for a in unique_alts:
            ok = a["original_product_id"] or a["original_name"]
            if ok not in best_alt_by_orig:
                best_alt_by_orig[ok] = a
        potential_savings = round(sum(a.get("estimated_savings_egp", 0) for a in best_alt_by_orig.values()), 2)

        # Strategy 1: Single Store
        best_single = next((sc for sc in store_comparisons if sc["matching_products"] > 0), None)
        single_store_strategy = (
            {
                "store_id": best_single["store_id"],
                "store_name": best_single["store_name"],
                "coverage_pct": best_single["coverage_pct"],
                "is_complete_basket": best_single["is_complete_basket"],
                "total_cost_egp": best_single["known_subtotal_egp"],
                "missing_items": best_single["missing_items"],
                "reason": (
                    f"Best single-store option ({best_single['coverage_pct']}% coverage"
                    + ("" if best_single["is_complete_basket"] else ", partial basket")
                    + ")."
                ),
            }
            if best_single
            else None
        )

        # Strategy 2: Multi-Store (OR-Tools)
        multi_store_strategy = (
            None
            if single_store_only
            else self._solve_multi_store_ortools(
                optimizable_entries,
                stores=stores,
                max_stores=max_stores,
                transport_cost_egp=transport_cost_egp,
            )
        )

        # Strategy 3: Budget-Optimized (apply cheapest compatible alternatives)
        budget_opt_items = []
        budget_opt_total = 0.0
        swaps_applied = 0
        for r_item in resolved_items:
            ok = r_item["product_id"] or r_item["name"]
            alt = best_alt_by_orig.get(ok)
            if alt and alt.get("estimated_savings_egp", 0) > 0:
                swaps_applied += 1
                cost = round(alt["alternative_price_egp"] * r_item["quantity"], 2)
                budget_opt_total += cost
                budget_opt_items.append({
                    "item_name": r_item["name"],
                    "chosen_product": alt["alternative_name"],
                    "store_name": alt["alternative_store_name"],
                    "cost_egp": cost,
                    "saved_egp": alt["estimated_savings_egp"],
                    "swapped": True,
                })
            elif r_item.get("total_price_egp") is not None:
                budget_opt_total += r_item["total_price_egp"]
                budget_opt_items.append({
                    "item_name": r_item["name"],
                    "chosen_product": r_item["name"],
                    "store_name": r_item.get("store_name") or "Best available",
                    "cost_egp": r_item["total_price_egp"],
                    "saved_egp": 0.0,
                    "swapped": False,
                })

        budget_optimized_strategy = {
            "total_cost_egp": round(budget_opt_total, 2),
            "swaps_applied": swaps_applied,
            "within_budget": bool(budget_egp is None or budget_opt_total <= budget_egp),
            "items": budget_opt_items,
            "reason": (
                f"Applied {swaps_applied} compatible cheaper alternative(s) to reduce total product cost."
                if swaps_applied > 0
                else "Current items are already the lowest-cost compatible options available."
            ),
        }

        known_total = round(confirmed_subtotal + estimated_subtotal, 2)
        remaining = round(budget_egp - known_total, 2) if budget_egp is not None and budget_egp > 0 else None
        util_pct = round((known_total / budget_egp) * 100, 1) if budget_egp and budget_egp > 0 else 0.0

        if unpriced_count > 0 and known_total == 0:
            b_status = "insufficient_data"
        elif budget_egp is not None and budget_egp > 0:
            if known_total > budget_egp:
                b_status = "exceeded"
            elif unpriced_count > 0:
                b_status = "incomplete_within_budget"
            else:
                b_status = "within_budget"
        else:
            b_status = "no_budget_set"

        # Cost range only when we have priced items
        est_range = None
        if known_total > 0:
            low = round(max(0.0, budget_opt_total if budget_opt_total > 0 else known_total), 2)
            high = round(known_total * (1.15 if unpriced_count > 0 else 1.0), 2)
            est_range = {"min_egp": min(low, known_total), "max_egp": max(high, known_total)}

        return {
            "overview": {
                "budget_egp": budget_egp,
                "confirmed_subtotal_egp": round(confirmed_subtotal, 2),
                "estimated_subtotal_egp": round(estimated_subtotal, 2),
                "known_total_egp": known_total,
                "remaining_budget_egp": remaining,
                "budget_utilization_pct": util_pct,
                "total_items": total_req,
                "confirmed_priced_items": confirmed_count,
                "estimated_priced_items": estimated_count,
                "unpriced_items": unpriced_count,
                "is_incomplete_total": unpriced_count > 0,
                "budget_status": b_status,
                "estimated_cost_range": est_range,
                "cost_by_category": [
                    {"category": k, "total_egp": v}
                    for k, v in sorted(cost_by_cat.items(), key=lambda kv: -kv[1])
                ],
                "potential_savings_egp": potential_savings,
            },
            "items": resolved_items,
            "store_comparison": store_comparisons,
            "alternatives": unique_alts[:12],
            "optimization": {
                "single_store": single_store_strategy,
                "multi_store": multi_store_strategy,
                "budget_optimized": budget_optimized_strategy,
            },
            "price_insights": {
                "unavailable_items": unavailable_insights,
                "outdated_items": outdated_insights,
                "estimated_items": estimated_insights,
                "history_items": history_insights,
            },
        }

    # Optional SQLite shopping list persistence
    def list_saved_lists(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            lists = [dict(r) for r in conn.execute("SELECT * FROM shopping_lists ORDER BY updated_at DESC").fetchall()]
            for lst in lists:
                lst["items"] = [
                    dict(i)
                    for i in conn.execute(
                        "SELECT * FROM shopping_list_items WHERE list_id = ? ORDER BY item_id ASC",
                        (lst["list_id"],),
                    ).fetchall()
                ]
            return lists

    def save_shopping_list(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO shopping_lists (name, budget_egp, max_stores, transport_cost_egp, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.get("name") or "My Shopping List",
                    payload.get("budget_egp"),
                    int(payload.get("max_stores") or 2),
                    float(payload.get("transport_cost_egp") or 0.0),
                    now,
                    now,
                ),
            )
            list_id = cur.lastrowid
            for it in payload.get("items") or []:
                cur.execute(
                    """
                    INSERT INTO shopping_list_items (
                        list_id, product_id, ingredient_id, custom_name, brand, category,
                        package_size, package_unit, quantity, is_custom, manual_price_egp, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        list_id,
                        it.get("product_id"),
                        it.get("ingredient_id"),
                        it.get("name") or it.get("custom_name") or "Item",
                        it.get("brand"),
                        it.get("category"),
                        it.get("package_size"),
                        it.get("package_unit"),
                        float(it.get("quantity") or 1.0),
                        1 if not it.get("product_id") else 0,
                        it.get("manual_price_egp"),
                        now,
                    ),
                )
            conn.commit()
        return {"list_id": list_id, "status": "saved"}

    def delete_shopping_list(self, list_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM shopping_list_items WHERE list_id = ?", (list_id,))
            cur.execute("DELETE FROM shopping_lists WHERE list_id = ?", (list_id,))
            conn.commit()
            return cur.rowcount > 0
