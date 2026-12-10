"""
backend/routes/cart.py
======================
Smart Shopping Cart 2.0 and Store Price Comparison Routes.
Enriches SILLA_Recommendation CartBuilder output with:
- Price freshness metadata
- Clear optimization explanations
- Infeasible budget diagnostics (minimum feasible cost, cost drivers, tips)
- Complete vs incomplete store comparison distinctions
"""

from fastapi import APIRouter, HTTPException
from backend.schemas.schemas import CartGenerateRequest, CompareStoresRequest
from backend.services.price_intelligence import PriceIntelligenceService
from modules.recommendation.api import build_cart, compare_stores

router = APIRouter()
_price_svc = PriceIntelligenceService()


@router.post("/cart/generate")
def generate_cart(payload: CartGenerateRequest):
    """Build an optimized shopping cart with freshness & budget diagnostics."""
    try:
        cart = build_cart(
            recipe_ids=payload.recipe_ids,
            store_id=payload.store_id,
            servings=payload.servings,
            user_pantry=payload.user_pantry,
            budget_egp=payload.budget_egp,
            enable_substitutes=payload.enable_substitutes,
            optimize_budget=payload.optimize_budget,
        )

        # Enrich items with price freshness & build transparent explanations
        items = cart.get("cart_items") or []
        freshness_counts = {}
        for item in items:
            ing_id = item.get("ingredient_id")
            if ing_id:
                intel = _price_svc.get_offers_with_fallback(ing_id, store_id=item.get("store_id"))
                f_label = intel.get("freshness_summary", "recently_observed")
                item["price_freshness"] = f_label
                freshness_counts[f_label] = freshness_counts.get(f_label, 0) + 1

        explanations = []
        pantry_saved = cart.get("pantry_items_deducted_count") or 0
        if pantry_saved > 0:
            explanations.append(f"Excluded or reduced {pantry_saved} ingredient(s) already in your pantry.")
        if (cart.get("multi_recipe_savings_egp") or 0) > 0:
            explanations.append(
                f"Consolidated shared ingredients across recipes, saving {cart['multi_recipe_savings_egp']} EGP."
            )
        sub_count = sum(1 for i in items if i.get("is_substitute"))
        if sub_count > 0:
            explanations.append(f"Applied {sub_count} culinary substitute(s) for availability or budget.")
        if freshness_counts.get("stale") or freshness_counts.get("aging"):
            explanations.append("Some product prices are aging or stale; check observation dates before checkout.")

        total_cost = float(cart.get("smart_cart_total_egp") or 0.0)
        budget_analysis = cart.get("budget_analysis") or {}
        budget_status = str(budget_analysis.get("budget_status") or "").upper()
        pre_opt_cost = float(budget_analysis.get("original_cost_egp") or total_cost)
        dropped_count = len(budget_analysis.get("dropped_items") or [])

        budget_diagnostics = None
        if payload.budget_egp is not None and payload.budget_egp > 0:
            within = (
                ("EXCEEDED" not in budget_status)
                and (total_cost <= payload.budget_egp)
                and (pre_opt_cost <= payload.budget_egp)
                and (len(items) > 0)
            )
            top_drivers = sorted(
                [
                    {
                        "ingredient": i.get("canonical_name_ar") or i.get("product_name"),
                        "cost_egp": i.get("total_item_cost_egp") or 0.0,
                    }
                    for i in items
                ],
                key=lambda x: -x["cost_egp"],
            )[:3]
            budget_diagnostics = {
                "requested_budget_egp": payload.budget_egp,
                "best_achievable_cost_egp": round(pre_opt_cost, 2),
                "optimized_partial_cost_egp": round(total_cost, 2),
                "within_budget": within,
                "budget_status": budget_status or ("WITHIN_BUDGET" if within else "EXCEEDED"),
                "dropped_items_count": dropped_count,
                "difference_egp": round(pre_opt_cost - payload.budget_egp, 2),
                "top_cost_drivers": top_drivers,
                "recommendations": (
                    []
                    if within
                    else [
                        "Enable pantry deduction for staple spices, oil, or flour you already have.",
                        "Reduce servings or remove optional garnishes to lower package counts.",
                        "Compare 'Cheapest Mix' across stores to save on high-cost proteins.",
                    ]
                ),
            }

        cart["explanations"] = explanations
        cart["freshness_summary"] = freshness_counts
        cart["budget_diagnostics"] = budget_diagnostics
        return cart
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Cart generation failed: {str(e)}")


@router.post("/cart/compare-stores")
def compare_all_stores(payload: CompareStoresRequest):
    """
    Compare total cart cost, coverage, and completeness across Egyptian stores.
    Explicitly distinguishes complete baskets from incomplete baskets.
    """
    try:
        res = compare_stores(
            recipe_ids=payload.recipe_ids,
            servings=payload.servings,
            user_pantry=payload.user_pantry,
        )
        rankings = res.get("store_rankings") or []
        complete_stores = [r for r in rankings if (r.get("missing_items_count") or 0) == 0]
        incomplete_stores = [r for r in rankings if (r.get("missing_items_count") or 0) > 0]
        for r in rankings:
            r["basket_completeness"] = (
                "complete_basket" if (r.get("missing_items_count") or 0) == 0 else "incomplete_basket"
            )

        res["cheapest_fully_available_store"] = (
            complete_stores[0]["store_name"] if complete_stores else None
        )
        res["incomplete_stores_count"] = len(incomplete_stores)
        res["comparison_note"] = (
            "Stores with missing items may show lower totals because unavailable items are excluded from their basket sum."
            if incomplete_stores
            else "All evaluated stores have 100% item availability."
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Store comparison failed: {str(e)}")
