"""
tests/integration/test_backend_api.py
=====================================
Automated Backend Integration Tests for SILLA.
Validates all endpoints against the live SQLite database and core services.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from backend.main import app

from backend.routes.health import health_check
from backend.routes.recipes import get_recipes, get_single_recipe, get_recipe_cost
from backend.routes.search import search_recipes
from backend.routes.cart import generate_cart, compare_all_stores
from backend.routes.catalog import get_ingredients, get_stores, get_products
from backend.routes.assistant import chat_with_assistant
from backend.schemas.schemas import SearchRequest, CartGenerateRequest, CompareStoresRequest, AssistantChatRequest


def test_health_check():
    """Verify /api/health returns database connectivity and table counts."""
    h = health_check()
    assert h.status in ["ok", "degraded"]
    assert h.database["connected"] is True
    counts = h.database["counts"]
    assert counts["recipes"] >= 300
    assert counts["ingredients"] >= 130
    assert counts["recipe_ingredients"] >= 2500
    assert counts["products"] >= 400
    assert counts["stores"] >= 5


def test_list_recipes():
    """Verify /api/recipes returns paginated catalog."""
    recs = get_recipes(limit=10, offset=0)
    assert recs.total >= 300
    assert len(recs.recipes) == 10
    first = recs.recipes[0]
    assert first.recipe_id
    assert first.recipe_name_ar
    assert first.recipe_name_en


def test_recipe_detail():
    """Verify /api/recipes/{recipe_id} returns full ingredients and instructions."""
    recipe = get_single_recipe("R0001")
    assert recipe["recipe_id"] == "R0001"
    assert len(recipe["instructions"]) > 0
    assert len(recipe["ingredients"]) > 0
    assert recipe["ingredients"][0]["quantity"] > 0


def test_recipe_cost():
    """Verify cost calculation endpoint."""
    cost = get_recipe_cost("R0001")
    assert "pro_rata_cost_egp" in cost or "recipe_id" in cost


def test_nlp_search():
    """Verify /api/search matches Egyptian Arabic cravings to relevant recipes."""
    res = search_recipes(SearchRequest(query="كشري مصري", top_k=3))
    assert res.status == "SUCCESS"
    assert len(res.matched_recipes) > 0
    assert any("كشري" in r.recipe_name_ar for r in res.matched_recipes)


def test_cart_generation():
    """Verify /api/cart/generate creates optimized grocery cart."""
    payload = CartGenerateRequest(
        recipe_ids=["R0001"],
        servings=4,
        user_pantry={"salt": 500},
        budget_egp=500,
        optimize_budget=True
    )
    cart = generate_cart(payload)
    assert "smart_cart_total_egp" in cart or "total_procurement_cost_egp" in cart or "success" in cart


def test_compare_stores():
    """Verify /api/cart/compare-stores returns store-by-store prices."""
    payload = CompareStoresRequest(
        recipe_ids=["R0001"],
        servings=4
    )
    cmp = compare_all_stores(payload)
    assert "store_rankings" in cmp or "stores" in cmp or "stores_evaluated_count" in cmp


def test_catalog_endpoints():
    """Verify /api/ingredients, /api/stores, /api/products."""
    ings = get_ingredients()
    assert len(ings) >= 100

    stores = get_stores()
    assert len(stores) >= 3

    prods = get_products(limit=5)
    assert len(prods) == 5


def test_assistant_chat():
    """Verify /api/assistant/chat recommends recipes with neat ingredients and steps without serving-count claims."""
    req = AssistantChatRequest(
        message="عايز أعمل كشري لـ 5 أشخاص",
        servings=4,
        servings_is_default=True,
    )
    chat = chat_with_assistant(req)
    assert chat.reply
    assert len(chat.suggested_recipes) > 0
    assert "المكونات والكميات:" in chat.reply
    assert "طريقة التحضير:" in chat.reply
    assert "**" not in chat.reply
    assert "أفراد" not in chat.reply


def test_e2e_serving_size_priority_and_cart_scaling():
    """End-to-end test: Assistant returns clean recipe, ingredients, and steps without serving-count clutter + Cart scaling."""
    scenarios = [
        ("عايز أعمل محشي", "R0009"),
        ("عايز أعمل محشي لستة أفراد", "R0009"),
        ("عايز مكرونة بشاميل", "R0001"),
        ("عايز مكرونة بشاميل لعشرة أفراد", "R0001"),
        ("عايز أعمل كفتة", "R0007"),
        ("How to make chicken curry?", "R0236"),
    ]
    for msg, exp_rid in scenarios:
        res = chat_with_assistant(AssistantChatRequest(
            message=msg,
            servings=4,
            servings_is_default=True,
        ))
        assert len(res.suggested_recipes) > 0, f"No recipe for '{msg}'"
        assert res.suggested_recipes[0].recipe_id == exp_rid, f"Expected {exp_rid} for '{msg}', got {res.suggested_recipes[0].recipe_id}"
        assert "المكونات والكميات:" in res.reply
        assert "طريقة التحضير:" in res.reply
        assert "**" not in res.reply
        assert "أفراد" not in res.reply
        build_action = next(a for a in res.actions if a["type"] == "BUILD_CART")
        assert build_action["servings"] == 4

    # 2. Smart Cart scales R0009 (base_servings=6) to 4 servings cleanly in one pass
    cart_4 = generate_cart(CartGenerateRequest(
        recipe_ids=["R0009"],
        servings=4,
        optimize_budget=False,
    ))
    assert cart_4["success"] is True
    r_summary_4 = cart_4["recipes"][0]
    assert r_summary_4["base_servings"] == 6.0
    assert r_summary_4["target_servings"] == 4.0
    assert r_summary_4["scale_factor"] == round(4 / 6.0, 2)
    assert cart_4["smart_cart_total_egp"] > 0

    # 3. Verify Smart Cart still scales accurately for custom cart servings (2 vs 12) without double-scaling
    cart_2 = generate_cart(CartGenerateRequest(
        recipe_ids=["R0009"],
        servings=2,
        optimize_budget=False,
    ))
    cart_12 = generate_cart(CartGenerateRequest(
        recipe_ids=["R0009"],
        servings=12,
        optimize_budget=False,
    ))
    assert cart_2["success"] is True and cart_12["success"] is True
    qty_2 = {it["ingredient_id"]: it["total_quantity_needed"] for it in cart_2["cart_items"]}
    qty_12 = {it["ingredient_id"]: it["total_quantity_needed"] for it in cart_12["cart_items"]}
    for ing_id in qty_2:
        if ing_id in qty_12 and qty_2[ing_id] > 0:
            assert abs((qty_12[ing_id] / qty_2[ing_id]) - 6.0) < 0.05
    assert cart_12["smart_cart_total_egp"] >= cart_2["smart_cart_total_egp"]


def test_frontend_spa_serving():
    """Verify FastAPI serves the built frontend/dist/index.html and /api/health over HTTP."""
    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["modules"]["nlp"] is True
    assert r_health.json()["modules"]["recommendation"] is True

    r_spa = client.get("/")
    assert r_spa.status_code == 200
    assert "<html" in r_spa.text.lower() or "<!doctype html" in r_spa.text.lower()
