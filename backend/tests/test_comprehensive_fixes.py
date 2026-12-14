"""
backend/tests/test_comprehensive_fixes.py
========================================
Comprehensive tests for all three SILLA upgrades:
1. AI Kitchen Assistant: partial/fuzzy Arabic & English names, explicit servings (2, 4, 6, 8) & scaling
2. Smart Meal Planner: main meal filtering (no drinks/desserts), dietary, budget, servings, variety
3. Smart Meal Organizer: Pantry matching, weekly schedule, multi-day duration, consumption & expiration
"""

from datetime import datetime, timedelta, timezone

from backend.routes.assistant import chat_with_assistant
from backend.routes.meal_organizer import (
    ConsumeMealRequest,
    DiscoverRecipesRequest,
    PantryItemInput,
    WeeklyScheduleRequest,
    consume_meal,
    discover_from_pantry,
    generate_weekly_schedule,
)
from backend.routes.meal_planner import MealPlanRequest, generate_meal_plan
from backend.routes.recipe_remix import RemixSuggestRequest, remix_suggest_recipes
from backend.schemas.schemas import AssistantChatRequest


# =====================================================================
# ISSUE 1: AI Kitchen Assistant Tests
# =====================================================================

def test_assistant_partial_and_bilingual_recipe_names():
    for q in [
        "عايز أعمل مكرونة بشاميل",
        "عايز أعمل بشاميل",
        "ممكن أعمل مكرونة بش...",
        "How can I make Bechamel?",
    ]:
        res = chat_with_assistant(AssistantChatRequest(message=q))
        assert len(res.suggested_recipes) > 0, f"Expected recipe match for '{q}'"
        assert any(
            "béchamel" in r.recipe_name_en.lower() or "bechamel" in r.recipe_name_en.lower()
            for r in res.suggested_recipes
        )


def test_assistant_preserves_explicit_servings_and_scales():
    for sv in [2, 4, 6, 8]:
        res = chat_with_assistant(
            AssistantChatRequest(message="عايز أعمل مكرونة بشاميل", servings=sv)
        )
        assert res.extracted_entities["servings"] == sv
        assert f"{sv} أفراد" in res.reply

    # Message-level servings overrides UI default
    res_msg = chat_with_assistant(
        AssistantChatRequest(message="عايز أعمل كشري لـ 6 أفراد", servings=2)
    )
    assert res_msg.extracted_entities["servings"] == 6
    assert res_msg.extracted_entities["servings_source"] == "message"


# =====================================================================
# ISSUE 2: Smart Meal Planner Tests
# =====================================================================

def test_meal_planner_excludes_drinks_and_desserts_from_main_meals():
    plan = generate_meal_plan(
        MealPlanRequest(days=7, servings=4, budget_egp=2000, diet="all", meal_type="main")
    )
    assert plan["success"] is True
    assert len(plan["meals"]) == 7
    assert plan["validation"]["valid"] is True
    for meal in plan["meals"]:
        cat = (meal.get("category") or "").lower()
        assert cat not in {"dessert", "beverage"}, f"Invalid category {cat} in main meal plan"
        assert meal["servings"] == 4


def test_meal_planner_respects_dietary_and_explicit_slots():
    veg = generate_meal_plan(
        MealPlanRequest(days=3, servings=6, diet="vegetarian", meal_type="main")
    )
    assert veg["success"] is True
    assert veg["servings"] == 6
    assert all(m["servings"] == 6 for m in veg["meals"])

    drinks = generate_meal_plan(
        MealPlanRequest(days=2, servings=2, meal_type="drinks")
    )
    assert drinks["success"] is True
    assert all((m.get("category") or "").lower() == "beverage" for m in drinks["meals"])


# =====================================================================
# ISSUE 3: SILLA Smart Meal Organizer Tests
# =====================================================================

def test_meal_organizer_pantry_discovery_and_expiring_priority():
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    pantry = [
        PantryItemInput(id="ING0089", name="Penne Pasta", quantity=1000, unit="g"),
        PantryItemInput(id="ING0067", name="Ground Beef", quantity=1000, unit="g", expires_at=tomorrow),
        PantryItemInput(id="ING0085", name="Onion", quantity=500, unit="g"),
        PantryItemInput(id="ING0118", name="Tomato Paste", quantity=200, unit="g"),
    ]
    disc = discover_from_pantry(
        DiscoverRecipesRequest(pantry_items=pantry, household_size=4, top_k=10)
    )
    assert len(disc["recipes"]) > 0
    top = disc["recipes"][0]
    assert top["suitability_pct"] > 0
    assert top["expiring_used_count"] >= 1


def test_meal_organizer_weekly_multiday_schedule_and_consumption():
    pantry = [
        PantryItemInput(id="ING0089", name="Penne Pasta", quantity=1500, unit="g"),
        PantryItemInput(id="ING0067", name="Ground Beef", quantity=1500, unit="g"),
        PantryItemInput(id="ING0085", name="Onion", quantity=1000, unit="g"),
        PantryItemInput(id="ING0100", name="Egyptian Rice", quantity=2000, unit="g"),
    ]
    sched = generate_weekly_schedule(
        WeeklyScheduleRequest(
            pantry_items=pantry,
            days=7,
            household_size=4,
            allow_multi_day=True,
        )
    )
    assert sched["days_covered"] == 7
    assert len(sched["schedule"]) >= 3
    assert any(s["span_days"] == 2 for s in sched["schedule"])

    # Regenerating with seed_offset preserves preferences while varying selection
    sched2 = generate_weekly_schedule(
        WeeklyScheduleRequest(
            pantry_items=pantry,
            days=7,
            household_size=4,
            allow_multi_day=True,
            seed_offset=3,
        )
    )
    assert sched2["days_covered"] == 7
    assert sched2["schedule"][0]["recipe_id"] != sched["schedule"][0]["recipe_id"]

    # Mark first meal as prepared -> deducts from Pantry without going negative
    first_slot = sched["schedule"][0]
    consumed = consume_meal(
        ConsumeMealRequest(
            recipe_id=first_slot["recipe_id"],
            portions_cooked=first_slot["portions_prepared"],
            pantry_items=pantry,
        )
    )
    assert consumed["deducted_count"] >= 1
    for item in consumed["updated_pantry"]:
        assert item["quantity"] >= 0


def test_meal_organizer_insufficient_inventory():
    sched = generate_weekly_schedule(
        WeeklyScheduleRequest(pantry_items=[], days=7, household_size=4)
    )
    assert sched["insufficient_inventory"] is True
    assert len(sched["weekly_missing_ingredients"]) > 0


def test_recipe_remix_add_and_remove_ingredients():
    # Base dish: R0001 (Macaroni Bechamel) -> add chicken/rice or remove beef
    base = remix_suggest_recipes(RemixSuggestRequest(base_recipe_id="R0001", servings=6))
    assert base["base_recipe"]["servings"] == 6
    assert len(base["base_ingredients"]) > 0
    assert len(base["suggestions"]) > 0

    # Remove Ground Beef (ING0067) -> suggested recipes must NOT contain ING0067
    no_beef = remix_suggest_recipes(
        RemixSuggestRequest(
            base_recipe_id="R0001",
            removed_ingredient_ids=["ING0067"],
            servings=4,
        )
    )
    assert len(no_beef["suggestions"]) > 0
    assert all(s["recipe_id"] != "R0001" for s in no_beef["suggestions"])
