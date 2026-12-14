"""
backend/routes/shopping_planner.py
===================================
REST API Routes for SILLA Smart Shopping Planner.
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.services.shopping_planner import SmartShoppingPlannerService

router = APIRouter()
_planner_svc = SmartShoppingPlannerService()


class ShoppingListItemInput(BaseModel):
    item_key: Optional[str] = None
    product_id: Optional[str] = None
    ingredient_id: Optional[str] = None
    name: Optional[str] = None
    custom_name: Optional[str] = None
    name_ar: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    package_size: Optional[float] = Field(default=None, gt=0)
    package_unit: Optional[str] = None
    quantity: float = Field(default=1.0, gt=0, le=1000)
    manual_price_egp: Optional[float] = Field(default=None, gt=0, le=100000)


class ShoppingListEvaluateRequest(BaseModel):
    items: List[ShoppingListItemInput] = Field(default_factory=list)
    budget_egp: Optional[float] = Field(default=None, ge=0, le=500000)
    max_stores: int = Field(default=2, ge=1, le=8)
    single_store_only: bool = False
    transport_cost_egp: float = Field(default=0.0, ge=0, le=10000)


class ShoppingListSaveRequest(BaseModel):
    name: str = Field(default="My Shopping List", min_length=1, max_length=120)
    budget_egp: Optional[float] = Field(default=None, ge=0, le=500000)
    max_stores: int = Field(default=2, ge=1, le=8)
    transport_cost_egp: float = Field(default=0.0, ge=0, le=10000)
    items: List[ShoppingListItemInput] = Field(default_factory=list)


@router.get("/shopping-planner/search")
def search_shopping_products(
    q: str = Query("", max_length=120),
    store_id: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(25, ge=1, le=100),
):
    """Search supermarket products in Arabic or English with normalized unit prices & status."""
    return {
        "products": _planner_svc.search_products(
            query=q, store_id=store_id, category=category, limit=limit
        )
    }


@router.post("/shopping-planner/evaluate")
def evaluate_shopping_list(payload: ShoppingListEvaluateRequest):
    """Evaluate a shopping list: budget, store comparison, alternatives, 3 optimization strategies, price insights."""
    try:
        return _planner_svc.evaluate_shopping_list(
            items=[it.model_dump() for it in payload.items],
            budget_egp=payload.budget_egp,
            max_stores=payload.max_stores,
            single_store_only=payload.single_store_only,
            transport_cost_egp=payload.transport_cost_egp,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to evaluate shopping list right now.")


@router.get("/shopping-planner/lists")
def get_saved_shopping_lists():
    """Retrieve saved shopping lists."""
    return {"lists": _planner_svc.list_saved_lists()}


@router.post("/shopping-planner/lists")
def save_shopping_list(payload: ShoppingListSaveRequest):
    """Persist a shopping list to SQLite."""
    return _planner_svc.save_shopping_list(payload.model_dump())


@router.delete("/shopping-planner/lists/{list_id}")
def delete_saved_shopping_list(list_id: int):
    """Delete a saved shopping list."""
    deleted = _planner_svc.delete_shopping_list(list_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Shopping list not found.")
    return {"deleted": True, "list_id": list_id}
