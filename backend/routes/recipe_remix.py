"""
backend/routes/recipe_remix.py
==============================
REST API Routes for SILLA Recipe Remix & Ingredient Customizer.
Lets users pick any recipe, inspect its real ingredients, add or remove
ingredients, and discover alternative dishes that match their modified set.
"""

import sqlite3
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.config import DB_PATH

router = APIRouter()


class RemixSuggestRequest(BaseModel):
    base_recipe_id: str
    added_ingredient_ids: List[str] = Field(default_factory=list)
    removed_ingredient_ids: List[str] = Field(default_factory=list)
    servings: int = Field(default=4, ge=1, le=20)
    top_k: int = Field(default=8, ge=1, le=20)


@router.post("/recipes/remix-suggest")
def remix_suggest_recipes(payload: RemixSuggestRequest):
    """
    Return the base recipe's scaled ingredients, then suggest alternative recipes
    that include added ingredients and exclude removed ingredients.
    """
    added_set = {x.strip() for x in payload.added_ingredient_ids if x and x.strip()}
    removed_set = {x.strip() for x in payload.removed_ingredient_ids if x and x.strip()}

    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        recipes = [dict(r) for r in conn.execute("SELECT * FROM recipes").fetchall()]
        ing_rows = {
            r["ingredient_id"]: dict(r)
            for r in conn.execute("SELECT * FROM ingredients").fetchall()
        }
        ri_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT ri.*, i.canonical_name_en, i.canonical_name_ar, i.category AS ing_category
                FROM recipe_ingredients ri
                LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id
                """
            ).fetchall()
        ]

    by_recipe: Dict[str, List[Dict[str, Any]]] = {}
    for row in ri_rows:
        by_recipe.setdefault(row["recipe_id"], []).append(row)

    base_rec = next((r for r in recipes if r["recipe_id"] == payload.base_recipe_id), None)
    if not base_rec:
        raise HTTPException(status_code=404, detail="Base recipe not found")

    base_ings_raw = by_recipe.get(base_rec["recipe_id"], [])
    base_srv = max(1, int(base_rec.get("base_servings") or 4))
    scale = payload.servings / base_srv

    base_ingredients = []
    base_ing_ids = set()
    for ing in base_ings_raw:
        iid = ing.get("ingredient_id")
        if iid:
            base_ing_ids.add(iid)
        qty = round(float(ing.get("quantity") or 1.0) * scale, 1)
        base_ingredients.append({
            "ingredient_id": iid,
            "name_en": ing.get("canonical_name_en") or ing.get("original_name"),
            "name_ar": ing.get("canonical_name_ar") or ing.get("original_name"),
            "quantity": int(qty) if qty == int(qty) else qty,
            "unit": ing.get("unit") or "unit",
            "category": ing.get("ing_category") or "Other",
            "removed": iid in removed_set,
        })

    # Target ingredient set after user adds & removes ingredients
    target_ids = (base_ing_ids - removed_set) | added_set
    added_details = [
        {
            "ingredient_id": iid,
            "name_en": ing_rows[iid]["canonical_name_en"],
            "name_ar": ing_rows[iid]["canonical_name_ar"],
            "unit": ing_rows[iid].get("default_unit") or "unit",
        }
        for iid in added_set
        if iid in ing_rows
    ]

    suggestions = []
    for rec in recipes:
        if rec["recipe_id"] == base_rec["recipe_id"]:
            continue
        c_ings = by_recipe.get(rec["recipe_id"], [])
        if not c_ings:
            continue
        c_ids = {i["ingredient_id"] for i in c_ings if i.get("ingredient_id")}

        # Must exclude removed ingredients if user explicitly removed something
        removed_hits = c_ids & removed_set
        if removed_set and removed_hits:
            continue

        added_hits = c_ids & added_set
        shared = c_ids & target_ids
        if not shared and not added_hits:
            continue

        # Score: prioritize matching ALL added ingredients, then highest Jaccard/overlap with target set
        added_ratio = (len(added_hits) / len(added_set)) if added_set else 1.0
        overlap_ratio = len(shared) / max(1, len(target_ids))
        jaccard = len(shared) / max(1, len(c_ids | target_ids))
        score = (added_ratio * 55.0) + (overlap_ratio * 30.0) + (jaccard * 15.0)

        match_pct = round(min(99.0, (len(shared) / max(1, len(target_ids))) * 100), 1)
        matched_ar = [
            ing_rows[i]["canonical_name_ar"]
            for i in shared if i in ing_rows
        ]
        matched_en = [
            ing_rows[i]["canonical_name_en"]
            for i in shared if i in ing_rows
        ]
        included_added_ar = [ing_rows[i]["canonical_name_ar"] for i in added_hits if i in ing_rows]
        included_added_en = [ing_rows[i]["canonical_name_en"] for i in added_hits if i in ing_rows]

        suggestions.append({
            "recipe_id": rec["recipe_id"],
            "recipe_name_en": rec["recipe_name_en"],
            "recipe_name_ar": rec["recipe_name_ar"],
            "category": rec.get("category"),
            "cuisine": rec.get("cuisine"),
            "prep_time_min": int(rec.get("prep_time_min") or 15),
            "cook_time_min": int(rec.get("cook_time_min") or 25),
            "difficulty": rec.get("difficulty") or "Medium",
            "servings": payload.servings,
            "match_pct": match_pct,
            "added_matched_count": len(added_hits),
            "included_added_ar": included_added_ar,
            "included_added_en": included_added_en,
            "matched_ingredients_ar": matched_ar[:6],
            "matched_ingredients_en": matched_en[:6],
            "_score": score,
        })

    suggestions.sort(key=lambda x: (-x["added_matched_count"], -x["_score"], -x["match_pct"]))
    top = suggestions[: payload.top_k]
    for s in top:
        s.pop("_score", None)

    return {
        "base_recipe": {
            "recipe_id": base_rec["recipe_id"],
            "recipe_name_en": base_rec["recipe_name_en"],
            "recipe_name_ar": base_rec["recipe_name_ar"],
            "category": base_rec.get("category"),
            "cuisine": base_rec.get("cuisine"),
            "prep_time_min": int(base_rec.get("prep_time_min") or 15),
            "cook_time_min": int(base_rec.get("cook_time_min") or 25),
            "servings": payload.servings,
        },
        "base_ingredients": base_ingredients,
        "added_ingredients": added_details,
        "removed_ingredient_ids": list(removed_set),
        "suggestions": top,
    }
