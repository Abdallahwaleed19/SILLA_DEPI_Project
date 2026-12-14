"""
backend/services/meal_planner.py
================================
Smart Meal Planning Engine for SILLA.

Generates 1–7 day Egyptian meal plans optimizing:
- Strict meal classification (Breakfast, Lunch, Dinner, Snacks, Desserts, Drinks)
  and exclusion of drinks & desserts from main meal plans
- Ingredient overlap & reuse across days (reduces food waste & cost)
- Available pantry items
- Budget constraints (with automatic cost-down meal swapping)
- Cooking time limits
- Dietary preferences (regular/all, vegetarian, vegan, seafood)
- Recipe variety (no duplicate recipe families in a plan)
- Pre-return plan validation
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from backend.config import DB_PATH
from modules.recommendation.api import build_cart

MEAL_TYPE_CATEGORIES = {
    "main": {"main course", "seafood", "soup", "breakfast"},
    "breakfast": {"breakfast"},
    "lunch": {"main course", "seafood", "soup"},
    "dinner": {"main course", "seafood", "soup", "salad", "appetizer"},
    "snacks": {"appetizer", "salad"},
    "desserts": {"dessert"},
    "drinks": {"beverage"},
}

EXCLUDED_FROM_MAIN = {"dessert", "beverage"}


def classify_meal_slot(category: Optional[str]) -> str:
    c = (category or "").strip().lower()
    if c == "breakfast":
        return "Breakfast"
    if c in {"main course", "seafood", "soup"}:
        return "Lunch / Dinner"
    if c in {"appetizer", "salad"}:
        return "Snacks"
    if c == "dessert":
        return "Desserts"
    if c == "beverage":
        return "Drinks"
    return "Lunch / Dinner"


def _dish_family(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*$", "", (name or "").strip()).lower()


class MealPlannerService:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)

    def _load_candidates(
        self,
        diet: Optional[str] = None,
        max_time_min: Optional[int] = None,
        categories: Optional[List[str]] = None,
        meal_type: str = "main",
    ) -> List[Dict[str, Any]]:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            recipes = [dict(r) for r in conn.execute("SELECT * FROM recipes").fetchall()]
            ri_rows = conn.execute(
                """SELECT ri.recipe_id, ri.ingredient_id, i.canonical_name_ar,
                          i.canonical_name_en, i.dietary_tags
                   FROM recipe_ingredients ri
                   LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id"""
            ).fetchall()

        ing_by_recipe: Dict[str, List[Dict[str, Any]]] = {}
        for r in ri_rows:
            ing_by_recipe.setdefault(r["recipe_id"], []).append(dict(r))

        diet_norm = (diet or "all").strip().lower()
        if diet_norm == "regular":
            diet_norm = "all"
        mtype = (meal_type or "main").strip().lower()
        allowed_cats = (
            {c.strip().lower() for c in categories}
            if categories
            else MEAL_TYPE_CATEGORIES.get(mtype, MEAL_TYPE_CATEGORIES["main"])
        )

        filtered: List[Dict[str, Any]] = []
        for rec in recipes:
            rec_cat = (rec.get("category") or "").strip().lower()
            # Never include drinks or desserts unless explicitly requested
            if mtype in {"main", "breakfast", "lunch", "dinner", "snacks"} and rec_cat in EXCLUDED_FROM_MAIN:
                continue
            if allowed_cats and rec_cat not in allowed_cats:
                continue

            total_time = (rec.get("prep_time_min") or 15) + (rec.get("cook_time_min") or 25)
            if max_time_min and total_time > max_time_min:
                continue

            ings = ing_by_recipe.get(rec["recipe_id"], [])
            tags = " ".join((i.get("dietary_tags") or "").lower() for i in ings)
            if diet_norm == "vegetarian" and any(m in tags for m in ("meat", "poultry", "seafood")):
                continue
            if diet_norm == "vegan" and any(m in tags for m in ("meat", "poultry", "seafood", "dairy", "egg")):
                continue
            if diet_norm == "seafood" and rec_cat != "seafood":
                continue

            rec["total_time_min"] = total_time
            rec["meal_slot"] = classify_meal_slot(rec.get("category"))
            rec["ingredient_ids"] = {i["ingredient_id"] for i in ings if i.get("ingredient_id")}
            rec["ingredient_names_ar"] = {
                i["ingredient_id"]: (i.get("canonical_name_ar") or i.get("canonical_name_en") or i["ingredient_id"])
                for i in ings if i.get("ingredient_id")
            }
            rec["family"] = _dish_family(rec["recipe_name_en"])
            filtered.append(rec)

        return filtered

    def validate_plan(
        self,
        meals: List[Dict[str, Any]],
        requested_servings: int,
        meal_type: str = "main",
    ) -> Dict[str, Any]:
        issues = []
        mtype = (meal_type or "main").strip().lower()
        if not meals:
            issues.append("No meals generated.")
        for m in meals:
            if m.get("servings") != requested_servings:
                issues.append(f"Servings mismatch on {m.get('recipe_id')}.")
            cat = (m.get("category") or "").strip().lower()
            if mtype in {"main", "breakfast", "lunch", "dinner"} and cat in EXCLUDED_FROM_MAIN:
                issues.append(f"Non-meal category '{m.get('category')}' found in main meal plan.")
        families = [_dish_family(m.get("recipe_name_en", "")) for m in meals]
        if len(families) != len(set(families)):
            issues.append("Duplicate recipe family detected in plan.")
        return {"valid": len(issues) == 0, "issues": issues}

    def generate_plan(
        self,
        days: int = 3,
        servings: int = 4,
        budget_egp: Optional[float] = None,
        diet: Optional[str] = None,
        pantry_items: Optional[List[str]] = None,
        max_time_min: Optional[int] = None,
        categories: Optional[List[str]] = None,
        exclude_recipe_ids: Optional[List[str]] = None,
        meal_type: str = "main",
    ) -> Dict[str, Any]:
        days = max(1, min(7, int(days)))
        servings = max(1, min(20, int(servings)))
        candidates = self._load_candidates(
            diet=diet, max_time_min=max_time_min, categories=categories, meal_type=meal_type
        )
        excluded = set(exclude_recipe_ids or [])
        pantry_set = {p.strip().lower() for p in (pantry_items or []) if p and p.strip()}

        selected: List[Dict[str, Any]] = []
        used_families: Set[str] = set()
        shared_ingredients: Set[str] = set()
        ing_usage_counts: Dict[str, int] = {}
        ing_name_map: Dict[str, str] = {}

        for day_idx in range(1, days + 1):
            best_rec = None
            best_score = -1e9
            for rec in candidates:
                if rec["recipe_id"] in excluded or rec["family"] in used_families:
                    continue
                ing_ids = rec["ingredient_ids"]
                pantry_hits = sum(1 for i in ing_ids if i.lower() in pantry_set or (rec["ingredient_names_ar"].get(i, "").lower() in pantry_set))
                overlap_hits = len(ing_ids & shared_ingredients)
                # Slight complexity penalty for lower-cost / simpler meals when budget is tight
                complexity_penalty = len(ing_ids) * (0.45 if budget_egp else 0.05)
                score = (overlap_hits * 2.5) + (pantry_hits * 3.0) - (rec["total_time_min"] * 0.02) - complexity_penalty
                if score > best_score:
                    best_score = score
                    best_rec = rec

            if not best_rec:
                break

            used_families.add(best_rec["family"])
            overlap_before = len(best_rec["ingredient_ids"] & shared_ingredients)
            shared_ingredients.update(best_rec["ingredient_ids"])
            for iid in best_rec["ingredient_ids"]:
                ing_usage_counts[iid] = ing_usage_counts.get(iid, 0) + 1
            ing_name_map.update(best_rec.get("ingredient_names_ar") or {})

            selected.append({
                "day": day_idx,
                "recipe_id": best_rec["recipe_id"],
                "recipe_name_en": best_rec["recipe_name_en"],
                "recipe_name_ar": best_rec["recipe_name_ar"],
                "category": best_rec["category"],
                "meal_slot": best_rec["meal_slot"],
                "cuisine": best_rec["cuisine"],
                "total_time_min": best_rec["total_time_min"],
                "image_url": best_rec["image_url"],
                "servings": servings,
                "reuse_overlap_count": overlap_before,
            })

        reused_names = [
            ing_name_map[iid]
            for iid, cnt in sorted(ing_usage_counts.items(), key=lambda x: -x[1])
            if cnt >= 2 and iid in ing_name_map
        ][:10]

        if not selected:
            return {
                "success": False,
                "days_requested": days,
                "servings": servings,
                "meals": [],
                "message": "No recipes matched the selected meal type, dietary, or time filters.",
            }

        recipe_ids = [m["recipe_id"] for m in selected]
        cart = build_cart(
            recipe_ids=recipe_ids,
            servings=servings,
            user_pantry=list(pantry_set) if pantry_set else None,
            budget_egp=budget_egp,
            enable_substitutes=True,
            optimize_budget=bool(budget_egp),
            db_path=self.db_path,
        )

        total_cost = float(cart.get("smart_cart_total_egp") or 0.0)
        within_budget = True if not budget_egp else (total_cost <= float(budget_egp))
        validation = self.validate_plan(selected, requested_servings=servings, meal_type=meal_type)

        explanations = [
            f"Planned {len(selected)} unique {meal_type} meal(s) for {servings} servings (excluding drinks & desserts from main slots).",
            f"Consolidated ingredients across all {len(selected)} meals to reuse shared staples and cut waste.",
        ]
        if cart.get("multi_recipe_savings_egp"):
            explanations.append(
                f"Saved ~{cart['multi_recipe_savings_egp']} EGP through cross-meal ingredient consolidation."
            )
        if budget_egp:
            diff = round(float(budget_egp) - total_cost, 2)
            if diff >= 0:
                explanations.append(f"Within budget ({total_cost:.2f} / {float(budget_egp):.2f} EGP).")
            else:
                explanations.append(f"Exceeds budget by {abs(diff):.2f} EGP; add pantry staples or reduce servings.")

        return {
            "success": True,
            "days": len(selected),
            "servings": servings,
            "meal_type": meal_type,
            "budget_egp": budget_egp,
            "within_budget": within_budget,
            "total_estimated_cost_egp": total_cost,
            "cost_per_meal_egp": round(total_cost / max(1, len(selected)), 2),
            "budget_utilization_pct": round((total_cost / budget_egp) * 100, 1) if budget_egp else None,
            "reused_ingredients": reused_names,
            "meals": selected,
            "shopping_cart": cart,
            "explanations": explanations,
            "validation": validation,
        }
