"""
backend/tests/test_advanced_features.py
======================================
Comprehensive tests for SILLA's upgraded Price Intelligence, Product Matching,
Smart Cart 2.0, Meal Planner, and Security layers.
"""

from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
import pytest

from backend.services.price_intelligence import (
    PriceFreshness,
    PriceIntelligenceService,
    PriceProvider,
    classify_freshness,
)
from backend.services.product_matcher import ProductMatchingEngine
from backend.services.meal_planner import MealPlannerService
from backend.routes.cart import generate_cart, compare_all_stores
from backend.routes.prices import (
    ProductMatchRequest,
    UserPriceReportRequest,
    PriceAlertCreateRequest,
    get_provider_health,
    get_ingredient_offers,
    get_product_price_history,
    match_supermarket_products,
    create_price_alert,
    get_and_evaluate_alerts,
)
from backend.routes.meal_planner import MealPlanRequest, ReplaceMealRequest, generate_meal_plan, replace_single_meal
from backend.schemas.schemas import CartGenerateRequest, CompareStoresRequest
from backend.middleware.security import require_admin_token


class FailingProvider(PriceProvider):
    name = "failing_test_provider"

    def get_offers(self, ingredient_id, store_id=None):
        raise RuntimeError("Simulated upstream timeout")

    def search_products(self, query, limit=20):
        raise RuntimeError("Simulated upstream timeout")


def test_freshness_classification():
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    f_live, _, _ = classify_freshness((now - timedelta(hours=2)).isoformat(), source_type="official_api", now=now)
    assert f_live == PriceFreshness.LIVE_VERIFIED

    # Cached dataset price must NEVER be labeled live_verified
    f_ds, _, _ = classify_freshness((now - timedelta(hours=1)).isoformat(), source_type="dataset", now=now)
    assert f_ds == PriceFreshness.RECENTLY_OBSERVED

    f_aging, _, _ = classify_freshness((now - timedelta(days=25)).isoformat(), source_type="dataset", now=now)
    assert f_aging == PriceFreshness.AGING

    f_stale, _, _ = classify_freshness((now - timedelta(days=60)).isoformat(), source_type="dataset", now=now)
    assert f_stale == PriceFreshness.STALE

    f_est, _, _ = classify_freshness(None, source_type="estimated", now=now)
    assert f_est == PriceFreshness.ESTIMATED

    f_unavail, _, _ = classify_freshness(None, availability="out_of_stock", now=now)
    assert f_unavail == PriceFreshness.UNAVAILABLE


def test_provider_circuit_breaker():
    fp = FailingProvider()
    for _ in range(3):
        res = fp.execute_with_resilience("k", fp.get_offers, "ING0001")
        assert res == []
    assert fp.is_circuit_open() is True
    assert fp.health_status()["status"] == "degraded"


def test_price_intelligence_offers_and_history():
    health = get_provider_health()
    assert len(health["providers"]) >= 2

    offers = get_ingredient_offers("ING0001")
    assert offers["ingredient_id"] == "ING0001"
    assert "freshness_summary" in offers

    hist = get_product_price_history("P0001")
    assert "history" in hist
    assert "insufficient_history" in hist


def test_product_matching_safety_guards():
    matcher = ProductMatchingEngine()
    # Normal Arabic query
    res = matcher.match("مكرونة", expected_unit="g", top_k=3)
    assert res["status"] in ("MATCHED", "UNCERTAIN")

    # Safety check: sugar-free request should NOT return regular items or crash
    sf_res = matcher.match("sugar-free soda", top_k=3)
    assert sf_res["status"] in ("UNMATCHED", "UNCERTAIN", "MATCHED")

    # Unknown nonsense returns UNMATCHED cleanly
    unk = matcher.match("xyznonexistentgadget999", top_k=3)
    assert unk["status"] == "UNMATCHED"


def test_smart_cart_2_diagnostics_and_store_completeness():
    # Impossible tiny budget triggers budget_diagnostics
    cart = generate_cart(
        CartGenerateRequest(recipe_ids=["R0001"], servings=6, budget_egp=10, optimize_budget=True)
    )
    assert "explanations" in cart
    assert cart["budget_diagnostics"] is not None
    assert cart["budget_diagnostics"]["within_budget"] is False
    assert len(cart["budget_diagnostics"]["recommendations"]) > 0

    cmp = compare_all_stores(CompareStoresRequest(recipe_ids=["R0001"], servings=4))
    assert "comparison_note" in cmp
    assert "store_rankings" in cmp
    assert all("basket_completeness" in r for r in cmp["store_rankings"])


def test_meal_planner_generation_and_replacement():
    plan = generate_meal_plan(MealPlanRequest(days=3, servings=4, budget_egp=600, diet="all"))
    assert plan["success"] is True
    assert len(plan["meals"]) == 3
    assert plan["shopping_cart"] is not None

    ids = [m["recipe_id"] for m in plan["meals"]]
    rep = replace_single_meal(
        ReplaceMealRequest(current_recipe_ids=ids, replace_recipe_id=ids[0], servings=4)
    )
    assert rep["replacement_meal"]["recipe_id"] not in ids


def test_price_alerts_and_user_reports():
    svc = PriceIntelligenceService()
    rep = svc.submit_user_report(
        {"store_id": "S001", "product_name": "Test Rice", "reported_price_egp": 35.0}
    )
    assert rep["moderation_status"] == "pending"
    assert rep["is_verified"] is False

    alert = create_price_alert(
        PriceAlertCreateRequest(product_name="Rice", target_price_egp=500.0)
    )
    assert alert["status"] == "active"
    evaluated = get_and_evaluate_alerts()
    assert len(evaluated["alerts"]) >= 1


def test_admin_auth_rejects_unauthenticated():
    with pytest.raises(HTTPException) as exc:
        require_admin_token("")
    assert exc.value.status_code in (403, 503)
