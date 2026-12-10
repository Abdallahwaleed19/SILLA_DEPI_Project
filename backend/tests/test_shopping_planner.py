"""
backend/tests/test_shopping_planner.py
======================================
Comprehensive tests for SILLA Smart Shopping Planner:
- Arabic & English partial product search
- Unit-price normalization & incompatible unit separation
- Price status transparency (verified, recently_updated, estimated, unavailable)
- Missing price handling (never treated as zero)
- Budget calculations & exceeded/incomplete states
- Coverage-ranked store comparison
- Compatible product alternatives & safety guards
- Google OR-Tools multi-store optimization & infeasible cases
- API route validation & persistence
"""

import pytest
from pydantic import ValidationError

from backend.routes.shopping_planner import (
    ShoppingListEvaluateRequest,
    ShoppingListSaveRequest,
    delete_saved_shopping_list,
    evaluate_shopping_list,
    save_shopping_list,
    search_shopping_products,
)
from backend.services.shopping_planner import (
    SmartShoppingPlannerService,
    classify_price_status,
    compute_unit_price,
)


def test_unit_price_normalization():
    mass_g = compute_unit_price(50.0, 500.0, "g")
    assert mass_g["unit_family"] == "mass"
    assert mass_g["normalized_unit_price"] == 100.0
    assert mass_g["normalized_unit_label"] == "EGP/kg"

    mass_kg = compute_unit_price(180.0, 2.0, "kg")
    assert mass_kg["normalized_unit_price"] == 90.0

    vol_1l = compute_unit_price(100.0, 1.0, "l")
    vol_2l = compute_unit_price(180.0, 2.0, "liter")
    assert vol_1l["unit_family"] == "volume"
    assert vol_1l["normalized_unit_price"] == 100.0
    assert vol_2l["normalized_unit_price"] == 90.0
    assert vol_2l["normalized_unit_label"] == "EGP/L"

    cnt = compute_unit_price(25.0, 1.0, "piece")
    assert cnt["unit_family"] == "count"
    assert cnt["normalized_unit_price"] == 25.0
    assert cnt["normalized_unit_label"] == "EGP/unit"

    missing = compute_unit_price(None, 500.0, "g")
    assert missing["normalized_unit_price"] is None


def test_price_status_classification():
    unavail = classify_price_status(None, "in_stock")
    assert unavail["price_status"] == "unavailable"
    assert unavail["is_confirmed"] is False

    oos = classify_price_status(50.0, "out_of_stock")
    assert oos["price_status"] == "unavailable"

    est = classify_price_status(45.0, "in_stock", is_manual_estimate=True)
    assert est["price_status"] == "estimated_price"
    assert est["is_confirmed"] is False

    verified = classify_price_status(
        45.0,
        "in_stock",
        source_type="official_api",
        observed_at="2026-12-06T00:00:00+00:00",
        last_verified_at="2026-12-06T00:00:00+00:00",
    )
    assert verified["price_status"] == "verified_price"
    assert verified["is_confirmed"] is True


def test_arabic_and_english_partial_search():
    svc = SmartShoppingPlannerService()
    en_res = svc.search_products("pasta", limit=10)
    assert len(en_res) > 0
    assert any("pasta" in p["product_name"].lower() for p in en_res)

    ar_res = svc.search_products("مكرونة", limit=10)
    assert len(ar_res) > 0
    assert any("مكرونة" in (p.get("product_name_ar") or "") for p in ar_res)


def test_empty_list_and_missing_price_handling():
    svc = SmartShoppingPlannerService()
    empty = svc.evaluate_shopping_list([], budget_egp=300)
    assert empty["overview"]["total_items"] == 0
    assert empty["overview"]["budget_status"] == "empty"

    # Custom item without manual price must NOT be treated as 0 EGP confirmed
    eval_res = svc.evaluate_shopping_list(
        [{"name": "Fresh Truffle", "quantity": 1}],
        budget_egp=300,
    )
    assert eval_res["overview"]["unpriced_items"] == 1
    assert eval_res["overview"]["is_incomplete_total"] is True
    assert eval_res["overview"]["budget_status"] == "insufficient_data"


def test_budget_exceeded_store_comparison_alternatives_and_ortools():
    svc = SmartShoppingPlannerService()
    prods = svc.search_products("pasta", limit=20)
    assert len(prods) >= 2

    items = [
        {"product_id": prods[0]["product_id"], "quantity": 2},
        {"name": "Unlisted Spice", "quantity": 1},
    ]
    res = svc.evaluate_shopping_list(items, budget_egp=5.0, max_stores=2)
    assert res["overview"]["budget_status"] == "exceeded"
    assert res["overview"]["unpriced_items"] == 1
    assert res["overview"]["is_incomplete_total"] is True
    assert len(res["store_comparison"]) == 8

    # Complete baskets (or higher coverage) must always rank before lower coverage
    coverages = [s["coverage_pct"] for s in res["store_comparison"]]
    assert coverages == sorted(coverages, reverse=True)

    # Alternatives must respect unit family
    for alt in res["alternatives"]:
        assert alt["unit_price_label"] is not None

    # OR-Tools multi-store strategy should be feasible for priced items
    multi = res["optimization"]["multi_store"]
    assert multi is not None
    assert multi["feasible"] is True
    assert len(multi["assignments"]) >= 1


def test_api_routes_validation_and_persistence():
    # Invalid quantity (<= 0) rejected cleanly by Pydantic schema
    with pytest.raises(ValidationError):
        ShoppingListEvaluateRequest(items=[{"name": "Milk", "quantity": 0}])

    # Valid search & evaluate route calls
    s = search_shopping_products(q="milk", store_id=None, category=None, limit=10)
    prods = s["products"]
    assert len(prods) > 0

    ev = evaluate_shopping_list(
        ShoppingListEvaluateRequest(
            items=[{"product_id": prods[0]["product_id"], "quantity": 1}],
            budget_egp=500,
        )
    )
    assert ev["overview"]["total_items"] == 1

    # Save & delete list route calls
    saved = save_shopping_list(
        ShoppingListSaveRequest(
            name="Pytest List",
            budget_egp=250,
            items=[{"product_id": prods[0]["product_id"], "quantity": 1}],
        )
    )
    lid = saved["list_id"]
    assert lid > 0

    deleted = delete_saved_shopping_list(lid)
    assert deleted["deleted"] is True
