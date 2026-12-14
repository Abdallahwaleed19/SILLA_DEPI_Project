"""
backend/routes/kitchen_hub.py
=============================
REST API Routes for SILLA Smart Kitchen & Prep Hub.
100% real recipe, ingredient, and pantry data.
"""

from typing import Dict, List, Optional
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from backend.services.kitchen_hub import KitchenHubService

router = APIRouter()
_hub_svc = KitchenHubService()


class KitchenPlanRequest(BaseModel):
    recipe_ids: List[str] = Field(default_factory=list)
    servings: Dict[str, int] = Field(default_factory=dict)
    user_pantry: Dict[str, float] = Field(default_factory=dict)
    substituted: Dict[str, str] = Field(default_factory=dict)


@router.get("/kitchen-hub/ingredients")
def search_canonical_ingredients(
    q: str = Query("", max_length=100),
    limit: int = Query(25, ge=1, le=100),
):
    """Search canonical ingredients in Arabic or English."""
    return {"ingredients": _hub_svc.search_ingredients(query=q, limit=limit)}


@router.post("/kitchen-hub/plan")
def build_kitchen_prep_plan(payload: KitchenPlanRequest):
    """Consolidate real recipe ingredients, deduct pantry, find culinary substitutes, and build prep timeline."""
    return _hub_svc.build_kitchen_plan(
        recipe_ids=payload.recipe_ids,
        servings=payload.servings,
        user_pantry=payload.user_pantry,
        substituted=payload.substituted,
    )
