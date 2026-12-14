"""
backend/routes/recipes.py
=========================
Recipe Catalog and Detail Routes.
"""

from typing import List, Optional
import sqlite3
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from backend.config import DB_PATH
from backend.schemas.schemas import RecipeListResponse, RecipeDetail, RecipeSummary
from backend.services.db_service import list_recipes, get_recipe_detail
from modules.recommendation.api import calculate_recipe_cost

router = APIRouter()


class PantrySuggestionsRequest(BaseModel):
    pantry_items: List[str] = []
    expiring_items: List[str] = []
    top_k: int = 8


@router.post("/recipes/pantry-suggestions")
def suggest_recipes_from_pantry(payload: PantrySuggestionsRequest):
    """Rank recipes by how many ingredients are already in the user's pantry (prioritizing expiring items)."""
    pantry_set = {p.strip().lower() for p in payload.pantry_items if p and p.strip()}
    expiring_set = {p.strip().lower() for p in payload.expiring_items if p and p.strip()}

    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        recipes = [dict(r) for r in conn.execute("SELECT * FROM recipes").fetchall()]
        ri_rows = conn.execute(
            """SELECT ri.recipe_id, ri.ingredient_id, ri.original_ingredient_name,
                      i.canonical_name_ar, i.canonical_name_en
               FROM recipe_ingredients ri
               LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id"""
        ).fetchall()

    by_recipe = {}
    for row in ri_rows:
        by_recipe.setdefault(row["recipe_id"], []).append(dict(row))

    scored = []
    for rec in recipes:
        ings = by_recipe.get(rec["recipe_id"], [])
        if not ings:
            continue
        matched = []
        missing = []
        expiring_hits = 0
        for ing in ings:
            keys = {
                (ing.get("ingredient_id") or "").lower(),
                (ing.get("canonical_name_en") or "").lower(),
                (ing.get("canonical_name_ar") or "").lower(),
                (ing.get("original_ingredient_name") or "").lower(),
            } - {""}
            if keys & pantry_set:
                matched.append(ing.get("canonical_name_ar") or ing.get("original_ingredient_name"))
                if keys & expiring_set:
                    expiring_hits += 1
            else:
                missing.append(ing.get("canonical_name_ar") or ing.get("original_ingredient_name"))

        coverage = len(matched) / len(ings)
        score = coverage + (expiring_hits * 0.25)
        scored.append({
            "recipe_id": rec["recipe_id"],
            "recipe_name_en": rec["recipe_name_en"],
            "recipe_name_ar": rec["recipe_name_ar"],
            "category": rec["category"],
            "image_url": rec["image_url"],
            "total_time_min": (rec.get("prep_time_min") or 15) + (rec.get("cook_time_min") or 25),
            "matched_count": len(matched),
            "total_ingredients": len(ings),
            "coverage_pct": round(coverage * 100, 1),
            "expiring_used_count": expiring_hits,
            "missing_ingredients": missing[:5],
            "_score": score,
        })

    scored.sort(key=lambda x: (-x["_score"], len(x["missing_ingredients"])))
    top = scored[: max(1, min(20, payload.top_k))]
    for item in top:
        item.pop("_score", None)
    return {"suggestions": top, "pantry_count": len(pantry_set)}


@router.get("/recipes", response_model=RecipeListResponse)
def get_recipes(
    search: Optional[str] = Query(None, description="Search by title or description"),
    category: Optional[str] = Query(None, description="Filter by category"),
    cuisine: Optional[str] = Query(None, description="Filter by cuisine"),
    limit: int = Query(400, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    """
    Retrieve paginated list of recipes with optional filters.
    """
    total, recipes = list_recipes(
        search=search,
        category=category,
        cuisine=cuisine,
        limit=limit,
        offset=offset
    )
    return RecipeListResponse(
        total=total,
        offset=offset,
        limit=limit,
        recipes=recipes
    )


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_single_recipe(recipe_id: str):
    """
    Retrieve full details for a single recipe, including ingredients and instructions.
    """
    recipe = get_recipe_detail(recipe_id)
    if not recipe:
        raise HTTPException(status_code=404, detail=f"Recipe '{recipe_id}' not found.")
    
    # Calculate estimated cost if possible
    try:
        cost_info = calculate_recipe_cost(recipe_id=recipe_id)
        recipe["estimated_cost_egp"] = cost_info.get("pro_rata_cost_egp")
    except Exception:
        pass

    return recipe


@router.get("/recipes/{recipe_id}/cost")
def get_recipe_cost(recipe_id: str, store_id: Optional[str] = None):
    """
    Calculates detailed procurement and pro-rata cost for a recipe.
    """
    try:
        return calculate_recipe_cost(recipe_id=recipe_id, store_id=store_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
