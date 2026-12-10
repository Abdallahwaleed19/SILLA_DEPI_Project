"""
backend/routes/prices.py
========================
Price Intelligence, Product Matching, Price History, User Reports, Alerts, and Admin Routes.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.middleware.security import enforce_rate_limit, require_admin_token
from backend.services.price_intelligence import PriceIntelligenceService
from backend.services.product_matcher import ProductMatchingEngine

router = APIRouter()
_price_svc = PriceIntelligenceService()
_matcher = ProductMatchingEngine()


class ProductMatchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    ingredient_id: Optional[str] = None
    expected_unit: Optional[str] = None
    expected_category: Optional[str] = None
    store_id: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)


class UserPriceReportRequest(BaseModel):
    product_id: Optional[str] = None
    ingredient_id: Optional[str] = None
    store_id: str = Field(..., min_length=1)
    product_name: str = Field(..., min_length=1)
    package_size: Optional[float] = Field(default=None, gt=0)
    package_unit: Optional[str] = None
    reported_price_egp: float = Field(..., gt=0, le=50000)
    availability: str = "in_stock"
    observed_date: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=300)


class PriceAlertCreateRequest(BaseModel):
    ingredient_id: Optional[str] = None
    product_id: Optional[str] = None
    product_name: str = Field(..., min_length=1)
    target_price_egp: float = Field(..., gt=0)
    preferred_store_id: Optional[str] = None
    notification_channel: str = "in_app"


class CSVImportRequest(BaseModel):
    csv_text: str = Field(..., min_length=10)
    source_reference: str = "admin_csv"


class ModerateReportRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")


@router.get("/prices/providers")
def get_provider_health():
    """Return reliability and circuit-breaker status of all price providers."""
    return {"providers": _price_svc.get_provider_health()}


@router.get("/prices/offers/{ingredient_id}")
def get_ingredient_offers(ingredient_id: str, store_id: Optional[str] = Query(None)):
    """Retrieve offers for an ingredient with freshness labels and fallback."""
    return _price_svc.get_offers_with_fallback(ingredient_id=ingredient_id, store_id=store_id)


@router.get("/prices/history/{product_id}")
def get_product_price_history(product_id: str):
    """Retrieve historical price observations for a product (never fabricated)."""
    return _price_svc.get_price_history(product_id=product_id)


@router.post("/prices/match")
def match_supermarket_products(payload: ProductMatchRequest):
    """Match an ingredient or query to compatible supermarket products with safety guards."""
    return _matcher.match(
        query=payload.query,
        ingredient_id=payload.ingredient_id,
        expected_unit=payload.expected_unit,
        expected_category=payload.expected_category,
        store_id=payload.store_id,
        top_k=payload.top_k,
    )


@router.post("/prices/reports", dependencies=[Depends(enforce_rate_limit)])
def submit_price_report(payload: UserPriceReportRequest, request: Request):
    """Submit a user price observation (stored as pending moderation, not verified)."""
    try:
        fp = request.client.host if request.client else "anonymous"
        return _price_svc.submit_user_report(payload.model_dump(), fingerprint=fp)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/prices/alerts")
def get_and_evaluate_alerts():
    """List active price alerts and evaluate them against current lowest prices."""
    return {"alerts": _price_svc.list_and_evaluate_alerts()}


@router.post("/prices/alerts", dependencies=[Depends(enforce_rate_limit)])
def create_price_alert(payload: PriceAlertCreateRequest):
    """Create a new target price alert for a product or ingredient."""
    return _price_svc.create_alert(payload.model_dump())


@router.post("/admin/prices/import-csv", dependencies=[Depends(require_admin_token)])
def admin_import_csv(payload: CSVImportRequest):
    """Admin-only CSV price observation import."""
    try:
        return _price_svc.import_csv_prices(payload.csv_text, source_reference=payload.source_reference)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/admin/prices/moderate/{report_id}", dependencies=[Depends(require_admin_token)])
def admin_moderate_report(report_id: int, payload: ModerateReportRequest):
    """Admin-only moderation of user-submitted price reports."""
    try:
        return _price_svc.moderate_user_report(report_id=report_id, decision=payload.decision)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
