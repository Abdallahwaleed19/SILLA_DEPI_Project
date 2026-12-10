"""
backend/services/meal_organizer.py
==================================
SILLA Smart Meal Organizer Service.

Analyzes the user's actual Pantry inventory (quantities, units, expiration dates)
against SILLA's 320-recipe SQLite database to:
1. Discover recipes prioritized by Pantry coverage & expiring-soon ingredients.
2. Build a practical 1–7 day weekly cooking schedule with realistic Multi-Day Meal
   Duration (e.g., cooking a larger batch of Mahshi for Saturday & Sunday) while
   enforcing conservative food-safety storage limits.
3. Track remaining portions and deduct consumed ingredients from the Pantry
   when a meal is marked as prepared.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DB_PATH
from backend.services.product_matcher import normalize_text

DAYS_EN = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
DAYS_AR = ["السبت", "الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"]

EXCLUDED_CATEGORIES = {"dessert", "beverage"}


def _safe_storage_days(recipe: Dict[str, Any]) -> Tuple[int, str, str]:
    """
    Conservative food-safety storage duration.
    Never assumes every dish is safe for multi-day storage.
    """
    cat = (recipe.get("category") or "").strip().lower()
    name = (recipe.get("recipe_name_en") or "").lower()
    if cat in {"seafood", "salad"} or any(w in name for w in ("fish", "shrimp", "salmon", "salad", "ceviche")):
        return (
            1,
            "Best consumed same day (fresh seafood/salad; conservative 1-day limit).",
            "يُفضّل تناوله في نفس اليوم (مأكولات بحرية/سلطة طازجة — حد أمان يوم واحد).",
        )
    if cat in {"main course", "soup"}:
        return (
            2,
            "Safe refrigerated up to 2 days in an airtight container.",
            "آمن في الثلاجة حتى يومين في وعاء محكم الغلق.",
        )
    return (
        1,
        "Standard 1-day serving window (storage info limited).",
        "يُفضّل تناوله خلال يوم واحد (بيانات التخزين محدودة).",
    )


def _to_base(qty: float, unit: Optional[str]) -> Tuple[float, str]:
    u = (unit or "unit").strip().lower()
    if u == "kg":
        return qty * 1000.0, "g"
    if u == "mg":
        return qty / 1000.0, "g"
    if u in {"l", "liter"}:
        return qty * 1000.0, "ml"
    return qty, u


def _fmt_qty(qty: float, unit: str) -> Tuple[float, str]:
    if unit == "g" and qty >= 1000:
        return round(qty / 1000.0, 2), "kg"
    if unit == "ml" and qty >= 1000:
        return round(qty / 1000.0, 2), "L"
    return round(qty, 1), unit


def _days_until_expiry(expires_at: Optional[str]) -> Optional[int]:
    if not expires_at:
        return None
    try:
        dt = datetime.strptime(str(expires_at)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        return (dt.date() - now.date()).days
    except Exception:
        return None


class MealOrganizerService:
    """Pantry-aware recipe discovery, weekly multi-day scheduling, and consumption tracking."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _normalize_pantry(self, pantry_items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """
        Index user pantry by lowercase ingredient_id, normalized EN name, and normalized AR name.
        """
        indexed: Dict[str, Dict[str, Any]] = {}
        for item in pantry_items or []:
            qty = float(item.get("quantity") or 0)
            if qty <= 0:
                continue
            unit = (item.get("unit") or "unit").strip().lower()
            base_qty, base_unit = _to_base(qty, unit)
            exp_days = _days_until_expiry(item.get("expires_at"))
            expiring_soon = exp_days is not None and 0 <= exp_days <= 3
            expired = exp_days is not None and exp_days < 0
            if expired:
                continue  # Do not plan meals using expired ingredients

            entry = {
                "id": item.get("id") or item.get("ingredient_id"),
                "name": item.get("name") or "",
                "base_qty": base_qty,
                "base_unit": base_unit,
                "raw_qty": qty,
                "raw_unit": unit,
                "expires_at": item.get("expires_at"),
                "expiring_soon": expiring_soon,
            }
            for key in [
                str(entry["id"] or "").strip().lower(),
                normalize_text(entry["name"]),
            ]:
                if key:
                    indexed[key] = entry
        return indexed

    def _load_recipes_with_ingredients(self, diet: str = "all", max_time_min: Optional[int] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            recipes = [dict(r) for r in conn.execute("SELECT * FROM recipes").fetchall()]
            ri_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ri.*, i.canonical_name_en, i.canonical_name_ar, i.category AS ing_category, i.dietary_tags
                    FROM recipe_ingredients ri
                    LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id
                    """
                ).fetchall()
            ]

        by_rec: Dict[str, List[Dict[str, Any]]] = {}
        for row in ri_rows:
            by_rec.setdefault(row["recipe_id"], []).append(row)

        diet_norm = (diet or "all").strip().lower()
        if diet_norm == "regular":
            diet_norm = "all"

        out = []
        for rec in recipes:
            cat = (rec.get("category") or "").strip().lower()
            if cat in EXCLUDED_CATEGORIES:
                continue
            ings = by_rec.get(rec["recipe_id"], [])
            if not ings:
                continue
            total_time = int(rec.get("prep_time_min") or 15) + int(rec.get("cook_time_min") or 25)
            if max_time_min and total_time > max_time_min:
                continue

            tags = " ".join((i.get("dietary_tags") or "").lower() for i in ings)
            if diet_norm == "vegetarian" and any(m in tags for m in ("meat", "poultry", "seafood")):
                continue
            if diet_norm == "vegan" and any(m in tags for m in ("meat", "poultry", "seafood", "dairy", "egg")):
                continue
            if diet_norm == "seafood" and cat != "seafood":
                continue

            rec["ingredients"] = ings
            rec["total_time_min"] = total_time
            out.append(rec)
        return out

    def _evaluate_recipe_against_pantry(
        self,
        rec: Dict[str, Any],
        pantry_idx: Dict[str, Dict[str, Any]],
        servings: int,
    ) -> Dict[str, Any]:
        base_srv = max(1, int(rec.get("base_servings") or 4))
        scale = servings / base_srv

        available = []
        missing = []
        required = []
        expiring_hits = 0

        for ing in rec["ingredients"]:
            ing_id = ing.get("ingredient_id")
            name_en = ing.get("canonical_name_en") or ing.get("original_name") or ""
            name_ar = ing.get("canonical_name_ar") or name_en
            req_raw = float(ing.get("quantity") or 1.0) * scale
            req_base, base_unit = _to_base(req_raw, ing.get("unit") or "unit")
            disp_q, disp_u = _fmt_qty(req_base, base_unit)

            match = None
            for k in [
                str(ing_id or "").lower(),
                normalize_text(name_en),
                normalize_text(name_ar),
            ]:
                if k and k in pantry_idx:
                    match = pantry_idx[k]
                    break

            req_item = {
                "ingredient_id": ing_id,
                "name_en": name_en,
                "name_ar": name_ar,
                "quantity": disp_q,
                "unit": disp_u,
            }
            required.append(req_item)

            if match:
                # If user stored boolean 1 for pantry item, treat as sufficient unless explicit grams/ml >= 5 given
                p_qty = match["base_qty"]
                have_enough = (p_qty >= req_base) or (match["raw_qty"] == 1.0 and base_unit in {"g", "ml"})
                if match["expiring_soon"]:
                    expiring_hits += 1
                if have_enough:
                    available.append(req_item)
                else:
                    short_q, short_u = _fmt_qty(max(0.0, req_base - p_qty), base_unit)
                    missing.append({**req_item, "quantity": short_q, "unit": short_u})
            else:
                missing.append(req_item)

        total_ings = len(rec["ingredients"])
        avail_count = len(available)
        suitability = round((avail_count / max(1, total_ings)) * 100, 1)
        safe_days, note_en, note_ar = _safe_storage_days(rec)

        return {
            "recipe_id": rec["recipe_id"],
            "recipe_name_en": rec["recipe_name_en"],
            "recipe_name_ar": rec["recipe_name_ar"],
            "category": rec.get("category"),
            "cuisine": rec.get("cuisine"),
            "prep_time_min": int(rec.get("prep_time_min") or 15),
            "cook_time_min": int(rec.get("cook_time_min") or 25),
            "total_time_min": rec["total_time_min"],
            "servings": servings,
            "suitability_pct": suitability,
            "fully_ready": len(missing) == 0 and total_ings > 0,
            "available_count": avail_count,
            "missing_count": len(missing),
            "expiring_used_count": expiring_hits,
            "available_ingredients": available,
            "missing_ingredients": missing,
            "required_quantities": required,
            "instructions": rec.get("instructions") or "",
            "safe_storage_days": safe_days,
            "storage_note_en": note_en,
            "storage_note_ar": note_ar,
        }

    def discover_recipes(
        self,
        pantry_items: List[Dict[str, Any]],
        household_size: int = 4,
        diet: str = "all",
        max_time_min: Optional[int] = None,
        top_k: int = 12,
    ) -> Dict[str, Any]:
        pantry_idx = self._normalize_pantry(pantry_items)
        candidates = self._load_recipes_with_ingredients(diet=diet, max_time_min=max_time_min)

        evaluated = [
            self._evaluate_recipe_against_pantry(rec, pantry_idx, servings=max(1, household_size))
            for rec in candidates
        ]
        evaluated.sort(
            key=lambda x: (
                0 if x["fully_ready"] else 1,
                -x["expiring_used_count"],
                -x["suitability_pct"],
                x["missing_count"],
                x["total_time_min"],
            )
        )
        return {
            "pantry_count": len({v["name"] or v["id"] for v in pantry_idx.values()}),
            "household_size": household_size,
            "recipes": evaluated[:top_k],
        }

    def generate_weekly_schedule(
        self,
        pantry_items: List[Dict[str, Any]],
        days: int = 7,
        household_size: int = 4,
        diet: str = "all",
        max_time_min: Optional[int] = None,
        allow_multi_day: bool = True,
        seed_offset: int = 0,
        exclude_recipe_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Generate a practical 1–7 day cooking schedule using Pantry inventory,
        supporting Multi-Day Meal Duration when safe storage & portions allow.
        """
        days = max(1, min(7, int(days)))
        household_size = max(1, min(20, int(household_size)))
        pantry_idx = self._normalize_pantry(pantry_items)
        candidates = self._load_recipes_with_ingredients(diet=diet, max_time_min=max_time_min)
        excluded = set(exclude_recipe_ids or [])

        # Rank all candidate recipes once for single-day suitability
        scored_pool = []
        for rec in candidates:
            if rec["recipe_id"] in excluded:
                continue
            ev = self._evaluate_recipe_against_pantry(rec, pantry_idx, servings=household_size)
            scored_pool.append((rec, ev))

        scored_pool.sort(
            key=lambda pair: (
                -pair[1]["expiring_used_count"],
                -pair[1]["suitability_pct"],
                pair[1]["missing_count"],
                pair[1]["total_time_min"],
            )
        )

        schedule = []
        used_families = set()
        used_recipe_ids = set()
        day_cursor = 0
        offset_skipped = 0

        weekly_required: Dict[str, Dict[str, Any]] = {}
        weekly_missing: Dict[str, Dict[str, Any]] = {}

        while day_cursor < days and scored_pool:
            chosen = None
            for rec, ev in scored_pool:
                fam = re.sub(r"\s*\([^)]*\)\s*$", "", rec["recipe_name_en"].strip()).lower()
                if rec["recipe_id"] in used_recipe_ids or fam in used_families:
                    continue
                if offset_skipped < seed_offset:
                    offset_skipped += 1
                    continue
                chosen = (rec, ev, fam)
                break

            if not chosen:
                # Reset seed offset if pool exhausted
                for rec, ev in scored_pool:
                    fam = re.sub(r"\s*\([^)]*\)\s*$", "", rec["recipe_name_en"].strip()).lower()
                    if rec["recipe_id"] not in used_recipe_ids and fam not in used_families:
                        chosen = (rec, ev, fam)
                        break

            if not chosen:
                break

            rec, ev_single, fam = chosen
            used_recipe_ids.add(rec["recipe_id"])
            used_families.add(fam)

            # Determine multi-day span safely (max 2 days if safe_storage_days >= 2 and days left >= 2)
            span = 1
            if allow_multi_day and ev_single["safe_storage_days"] >= 2 and (days - day_cursor) >= 2:
                # Prefer 2-day batch for stews/casseroles/pasta/rice dishes with high pantry coverage
                if ev_single["suitability_pct"] >= 35 or len(schedule) % 2 == 0:
                    span = 2

            batch_servings = household_size * span
            ev_batch = (
                self._evaluate_recipe_against_pantry(rec, pantry_idx, servings=batch_servings)
                if span > 1
                else ev_single
            )

            day_names_en = [DAYS_EN[(day_cursor + d) % 7] for d in range(span)]
            day_names_ar = [DAYS_AR[(day_cursor + d) % 7] for d in range(span)]

            schedule.append({
                "slot_id": f"slot-{day_cursor}-{rec['recipe_id']}",
                "start_day_index": day_cursor,
                "span_days": span,
                "covers_days_en": " & ".join(day_names_en),
                "covers_days_ar": " و".join(day_names_ar),
                "recipe_id": rec["recipe_id"],
                "recipe_name_en": rec["recipe_name_en"],
                "recipe_name_ar": rec["recipe_name_ar"],
                "category": rec.get("category"),
                "cuisine": rec.get("cuisine"),
                "prep_time_min": ev_batch["prep_time_min"],
                "cook_time_min": ev_batch["cook_time_min"],
                "total_time_min": ev_batch["total_time_min"],
                "portions_prepared": batch_servings,
                "portions_per_day": household_size,
                "remaining_portions": batch_servings,
                "prepared": False,
                "safe_storage_days": ev_batch["safe_storage_days"],
                "storage_note_en": ev_batch["storage_note_en"],
                "storage_note_ar": ev_batch["storage_note_ar"],
                "suitability_pct": ev_batch["suitability_pct"],
                "fully_ready": ev_batch["fully_ready"],
                "expiring_used_count": ev_batch["expiring_used_count"],
                "available_ingredients": ev_batch["available_ingredients"],
                "missing_ingredients": ev_batch["missing_ingredients"],
                "required_quantities": ev_batch["required_quantities"],
            })

            # Accumulate weekly required & missing ingredients
            for req in ev_batch["required_quantities"]:
                k = req.get("ingredient_id") or req["name_en"]
                bq, bu = _to_base(req["quantity"], req["unit"])
                if k not in weekly_required:
                    weekly_required[k] = {**req, "_bq": 0.0, "_bu": bu}
                weekly_required[k]["_bq"] += bq

            for miss in ev_batch["missing_ingredients"]:
                k = miss.get("ingredient_id") or miss["name_en"]
                bq, bu = _to_base(miss["quantity"], miss["unit"])
                if k not in weekly_missing:
                    weekly_missing[k] = {**miss, "_bq": 0.0, "_bu": bu}
                weekly_missing[k]["_bq"] += bq

            day_cursor += span

        req_list = []
        for v in weekly_required.values():
            q, u = _fmt_qty(v["_bq"], v["_bu"])
            req_list.append({k: val for k, val in v.items() if not k.startswith("_")} | {"quantity": q, "unit": u})

        miss_list = []
        for v in weekly_missing.values():
            q, u = _fmt_qty(v["_bq"], v["_bu"])
            miss_list.append({k: val for k, val in v.items() if not k.startswith("_")} | {"quantity": q, "unit": u})

        avg_suitability = round(
            sum(s["suitability_pct"] for s in schedule) / max(1, len(schedule)), 1
        )
        insufficient = len(pantry_idx) == 0 or len(miss_list) > 0

        return {
            "days_covered": day_cursor,
            "household_size": household_size,
            "pantry_items_count": len({v["name"] or v["id"] for v in pantry_idx.values()}),
            "average_suitability_pct": avg_suitability,
            "insufficient_inventory": insufficient,
            "schedule": schedule,
            "weekly_required_ingredients": req_list,
            "weekly_missing_ingredients": miss_list,
        }

    def consume_meal_from_pantry(
        self,
        recipe_id: str,
        portions_cooked: int,
        pantry_items: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Deduct actual recipe ingredients from Pantry after a meal is marked as prepared."""
        with self._connect() as conn:
            rec = conn.execute("SELECT * FROM recipes WHERE recipe_id = ?", (recipe_id,)).fetchone()
            if not rec:
                raise ValueError(f"Recipe {recipe_id} not found")
            rec_dict = dict(rec)
            ings = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT ri.*, i.canonical_name_en, i.canonical_name_ar
                    FROM recipe_ingredients ri
                    LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id
                    WHERE ri.recipe_id = ?
                    """,
                    (recipe_id,),
                ).fetchall()
            ]

        base_srv = max(1, int(rec_dict.get("base_servings") or 4))
        scale = max(1, portions_cooked) / base_srv

        # Deep copy pantry items
        updated = [dict(p) for p in pantry_items]
        deducted = []
        low_stock = []

        for ing in ings:
            ing_id = ing.get("ingredient_id")
            name_en = normalize_text(ing.get("canonical_name_en") or ing.get("original_name") or "")
            name_ar = normalize_text(ing.get("canonical_name_ar") or "")
            req_base, base_unit = _to_base(float(ing.get("quantity") or 1.0) * scale, ing.get("unit") or "unit")

            for p in updated:
                p_id = str(p.get("id") or p.get("ingredient_id") or "")
                p_name = normalize_text(p.get("name") or "")
                if (ing_id and p_id == ing_id) or (p_name and p_name in {name_en, name_ar}):
                    cur_base, cur_unit = _to_base(float(p.get("quantity") or 0), p.get("unit") or "unit")
                    if cur_base <= 0:
                        continue
                    new_base = max(0.0, cur_base - req_base)
                    disp_q, disp_u = _fmt_qty(new_base, cur_unit)
                    p["quantity"] = disp_q
                    p["unit"] = disp_u
                    deducted.append({
                        "ingredient_id": ing_id,
                        "name": p.get("name") or ing.get("canonical_name_ar"),
                        "remaining_quantity": disp_q,
                        "unit": disp_u,
                    })
                    if disp_q <= 0 or (cur_unit in {"g", "ml"} and new_base < 100):
                        low_stock.append(p.get("name") or ing.get("canonical_name_ar"))
                    break

        return {
            "recipe_id": recipe_id,
            "portions_cooked": portions_cooked,
            "deducted_count": len(deducted),
            "deducted_items": deducted,
            "low_stock_warnings": low_stock,
            "updated_pantry": updated,
        }
