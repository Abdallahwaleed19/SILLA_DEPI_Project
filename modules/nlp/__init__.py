"""
SILLA_NLP
=========
Smart Recipe Discovery & NLP Module for SILLA Project (DEPI Egypt).
"""

from modules.nlp.api import SillaRecipeMatcher, match_recipe
from modules.nlp.matching.hybrid_engine import HybridEngine
from modules.nlp.preprocessing.query_preprocessor import (
    clean_query_text,
    normalize_arabic,
    preprocess_query_bundle
)
from modules.nlp.intent_guard.domain_guard import DomainGuard

__all__ = [
    "SillaRecipeMatcher",
    "match_recipe",
    "HybridEngine",
    "DomainGuard",
    "clean_query_text",
    "normalize_arabic",
    "preprocess_query_bundle"
]
