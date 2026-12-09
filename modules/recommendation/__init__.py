"""
SILLA_Recommendation
====================
Recommendation Engine, Empirical Cost Calculation & Smart Multi-Recipe Cart
for SILLA — Smart Recipe Discovery and Shopping Assistant.
"""

from modules.recommendation.config import (
    DB_PATH,
    STAGING_DB_PATH,
    PRODUCTION_DB_PATH,
    NLP_SCORE_WEIGHT,
    AVAILABILITY_WEIGHT,
    CORE_RECIPE_BOOST,
    MIN_COVERAGE_THRESHOLD,
    STANDARD_UNIT_CONVERSIONS,
    PRODUCE_PIECE_WEIGHT_G,
)
from modules.recommendation.cost_calculator import (
    UnitConverter,
    CostCalculator,
)
from modules.recommendation.recommendation_engine import (
    RecommendationEngine,
)
from modules.recommendation.smart_cart import (
    SmartCart,
)
from modules.recommendation.cart_builder import (
    CartBuilder,
)
from modules.recommendation.api import (
    get_recommendations,
    calculate_recipe_cost,
    build_smart_cart,
    build_cart,
    compare_stores,
    get_recommendation_engine,
    get_cost_calculator,
    get_smart_cart,
    get_cart_builder,
)

__all__ = [
    "DB_PATH",
    "STAGING_DB_PATH",
    "PRODUCTION_DB_PATH",
    "NLP_SCORE_WEIGHT",
    "AVAILABILITY_WEIGHT",
    "CORE_RECIPE_BOOST",
    "MIN_COVERAGE_THRESHOLD",
    "STANDARD_UNIT_CONVERSIONS",
    "PRODUCE_PIECE_WEIGHT_G",
    "UnitConverter",
    "CostCalculator",
    "RecommendationEngine",
    "SmartCart",
    "CartBuilder",
    "get_recommendations",
    "calculate_recipe_cost",
    "build_smart_cart",
    "build_cart",
    "compare_stores",
    "get_recommendation_engine",
    "get_cost_calculator",
    "get_smart_cart",
    "get_cart_builder",
]
