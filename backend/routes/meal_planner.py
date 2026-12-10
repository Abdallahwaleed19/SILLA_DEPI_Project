"""
backend/routes/meal_planner.py
==============================
Smart Meal Planner Routes for SILLA.
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.meal_planner import MealPlannerService

router = APIRouter()
_planner = MealPlannerService()


class MealPlanRequest(BaseModel):
    days: int = Field(default=3, ge=1, le=7)
    servings: int = Field(default=4, ge=1, le=20)
    budget_egp: Optional[float] = Field(default=None, ge=0)
    diet: Optional[str] = "all"
    meal_type: str = "main"
    pantry_items: Optional[List[str]] = None
    max_time_min: Optional[int] = Field(default=None, ge=5, le=480)
    categories: Optional[List[str]] = None


class ReplaceMealRequest(BaseModel):
    current_recipe_ids: List[str] = Field(..., min_length=1)
    replace_recipe_id: str
    servings: int = Field(default=4, ge=1, le=20)
    budget_egp: Optional[float] = None
    diet: Optional[str] = "all"
    meal_type: str = "main"
    pantry_items: Optional[List[str]] = None
    max_time_min: Optional[int] = None


@router.post("/meal-planner/generate")
def generate_meal_plan(payload: MealPlanRequest):
    """Generate a multi-day meal plan optimizing pantry reuse and ingredient overlap."""
    return _planner.generate_plan(
        days=payload.days,
        servings=payload.servings,
        budget_egp=payload.budget_egp,
        diet=payload.diet,
        meal_type=payload.meal_type,
        pantry_items=payload.pantry_items,
        max_time_min=payload.max_time_min,
        categories=payload.categories,
    )


@router.post("/meal-planner/replace-meal")
def replace_single_meal(payload: ReplaceMealRequest):
    """Replace one recipe in an existing meal plan without regenerating all days."""
    if payload.replace_recipe_id not in payload.current_recipe_ids:
        raise HTTPException(status_code=400, detail="replace_recipe_id not in current_recipe_ids")
    candidates = _planner.generate_plan(
        days=1,
        servings=payload.servings,
        budget_egp=payload.budget_egp,
        diet=payload.diet,
        meal_type=payload.meal_type,
        pantry_items=payload.pantry_items,
        max_time_min=payload.max_time_min,
        exclude_recipe_ids=payload.current_recipe_ids,
    )
    if not candidates.get("meals"):
        raise HTTPException(status_code=404, detail="No alternative recipe found matching filters")
    return {"replacement_meal": candidates["meals"][0]}
