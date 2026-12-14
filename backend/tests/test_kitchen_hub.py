"""
backend/tests/test_kitchen_hub.py
=================================
Tests for SILLA Smart Kitchen & Prep Hub (100% real recipe/ingredient/pantry data).
"""

from backend.routes.kitchen_hub import (
    KitchenPlanRequest,
    build_kitchen_prep_plan,
    search_canonical_ingredients,
)


def test_kitchen_hub_empty_plan():
    res = build_kitchen_prep_plan(KitchenPlanRequest(recipe_ids=[]))
    assert res["summary"]["recipe_count"] == 0
    assert res["summary"]["readiness_pct"] == 0.0
    assert res["missing_items"] == []


def test_kitchen_hub_real_consolidation_pantry_and_substitutes():
    # Use two real recipes R0001 & R0002 from silla.db
    res_full = build_kitchen_prep_plan(
        KitchenPlanRequest(
            recipe_ids=["R0001", "R0002"],
            servings={"R0001": 4, "R0002": 4},
            user_pantry={},
        )
    )
    assert res_full["summary"]["recipe_count"] == 2
    assert res_full["summary"]["total_ingredients"] > 0
    assert res_full["summary"]["total_time_min"] > 0
    assert len(res_full["missing_items"]) == res_full["summary"]["total_ingredients"]
    assert len(res_full["prep_timeline"]["steps"][0]["steps_ar"]) > 0

    # Verify prep & cook time scales up when servings double
    res_double = build_kitchen_prep_plan(
        KitchenPlanRequest(recipe_ids=["R0001"], servings={"R0001": 8})
    )
    res_base = build_kitchen_prep_plan(
        KitchenPlanRequest(recipe_ids=["R0001"], servings={"R0001": 4})
    )
    assert res_double["summary"]["total_time_min"] > res_base["summary"]["total_time_min"]

    # Put first missing ingredient in pantry and verify deduction + readiness increase
    first_ing_id = res_full["missing_items"][0]["ingredient_id"]
    assert first_ing_id
    res_pantry = build_kitchen_prep_plan(
        KitchenPlanRequest(
            recipe_ids=["R0001", "R0002"],
            servings={"R0001": 4, "R0002": 4},
            user_pantry={first_ing_id: 1},
        )
    )
    assert res_pantry["summary"]["available_count"] >= 1
    assert res_pantry["summary"]["readiness_pct"] > 0.0

    # Test real culinary substitution if substitutes exist
    if res_pantry["substitutions"]:
        sub = res_pantry["substitutions"][0]
        res_sub = build_kitchen_prep_plan(
            KitchenPlanRequest(
                recipe_ids=["R0001", "R0002"],
                substituted={sub["for_ingredient_id"]: sub["substitute_id"]},
            )
        )
        assert any(it["is_substituted"] for it in res_sub["missing_items"] + res_sub["available_items"])


def test_search_canonical_ingredients_bilingual():
    en = search_canonical_ingredients(q="tomato", limit=10)
    assert len(en["ingredients"]) > 0
    ar = search_canonical_ingredients(q="طماطم", limit=10)
    assert len(ar["ingredients"]) > 0
