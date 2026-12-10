"""
backend/routes/meal_organizer.py
================================
REST API Routes for SILLA Smart Meal Organizer.
Replaces Price Comparison with Pantry-driven Weekly Meal Organization,
Multi-Day Meal Duration, and Ingredient Consumption Tracking.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.meal_organizer import MealOrganizerService

router = APIRouter()
_org_svc = MealOrganizerService()


class PantryItemInput(BaseModel):
    id: Optional[str] = None
    ingredient_id: Optional[str] = None
    name: str = ""
    quantity: float = Field(default=1.0, ge=0)
    unit: str = "unit"
    expires_at: Optional[str] = None


class DiscoverRecipesRequest(BaseModel):
    pantry_items: List[PantryItemInput] = Field(default_factory=list)
    household_size: int = Field(default=4, ge=1, le=20)
    diet: str = "all"
    max_time_min: Optional[int] = Field(default=None, ge=10, le=300)
    top_k: int = Field(default=12, ge=1, le=30)


class WeeklyScheduleRequest(BaseModel):
    pantry_items: List[PantryItemInput] = Field(default_factory=list)
    days: int = Field(default=7, ge=1, le=7)
    household_size: int = Field(default=4, ge=1, le=20)
    diet: str = "all"
    max_time_min: Optional[int] = Field(default=None, ge=10, le=300)
    allow_multi_day: bool = True
    seed_offset: int = Field(default=0, ge=0, le=100)
    exclude_recipe_ids: List[str] = Field(default_factory=list)


class ConsumeMealRequest(BaseModel):
    recipe_id: str
    portions_cooked: int = Field(default=4, ge=1, le=40)
    pantry_items: List[PantryItemInput] = Field(default_factory=list)


@router.post("/meal-organizer/discover")
def discover_from_pantry(payload: DiscoverRecipesRequest):
    """Discover recipes ranked by Pantry coverage and expiring-soon ingredients."""
    return _org_svc.discover_recipes(
        pantry_items=[p.model_dump() for p in payload.pantry_items],
        household_size=payload.household_size,
        diet=payload.diet,
        max_time_min=payload.max_time_min,
        top_k=payload.top_k,
    )


@router.post("/meal-organizer/weekly-schedule")
def generate_weekly_schedule(payload: WeeklyScheduleRequest):
    """Generate an interactive 1-7 day cooking schedule with multi-day meal duration."""
    return _org_svc.generate_weekly_schedule(
        pantry_items=[p.model_dump() for p in payload.pantry_items],
        days=payload.days,
        household_size=payload.household_size,
        diet=payload.diet,
        max_time_min=payload.max_time_min,
        allow_multi_day=payload.allow_multi_day,
        seed_offset=payload.seed_offset,
        exclude_recipe_ids=payload.exclude_recipe_ids,
    )


@router.post("/meal-organizer/consume")
def consume_meal(payload: ConsumeMealRequest):
    """Mark a meal as prepared and deduct consumed ingredient quantities from Pantry."""
    try:
        return _org_svc.consume_meal_from_pantry(
            recipe_id=payload.recipe_id,
            portions_cooked=payload.portions_cooked,
            pantry_items=[p.model_dump() for p in payload.pantry_items],
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
