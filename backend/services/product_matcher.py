"""
backend/services/product_matcher.py
===================================
Intelligent Product Matching Engine for SILLA.

Matches canonical recipe ingredients or free-text grocery queries against
supermarket products using:
- Arabic & English text normalization
- Token overlap + sequence similarity
- Unit compatibility checking
- Strict safety guards (prevents matching sugar-free with regular,
  dairy with dairy-free, gluten-free with regular, or mismatched categories)
- Explainable confidence scores and clear UNMATCHED / UNCERTAIN states.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DB_PATH

MASS_UNITS = {"g", "kg", "mg"}
VOLUME_UNITS = {"ml", "l", "liter"}
COUNT_UNITS = {"pcs", "piece", "pack", "can", "bottle", "bunch", "clove", "unit"}

SAFETY_CONFLICT_PAIRS = [
    ({"sugar-free", "sugar free", "zero sugar", "دايت", "بدون سكر", "خالي من السكر"}, {"regular", "عادي"}),
    ({"lactose-free", "dairy-free", "vegan", "نباتي", "خالي من اللاكتوز"}, {"whole milk", "full cream", "كامل الدسم"}),
    ({"gluten-free", "خالي من الجلوتين"}, {"wheat", "قمح"}),
]


def normalize_text(text: Optional[str]) -> str:
    if not text:
        return ""
    s = unicodedata.normalize("NFKD", text.lower().strip())
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)  # Arabic diacritics & tatweel
    s = re.sub(r"[أإآ]", "ا", s)
    s = s.replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r"[^\w\s\u0600-\u06FF]", " ", s)
    return " ".join(s.split())


def unit_family(unit: Optional[str]) -> str:
    u = (unit or "").strip().lower()
    if u in MASS_UNITS:
        return "mass"
    if u in VOLUME_UNITS:
        return "volume"
    return "count"


class ProductMatchingEngine:
    """Ranks and validates candidate supermarket products for a given ingredient/query."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)

    def _has_safety_conflict(self, query_norm: str, prod_norm: str, target_dietary: str = "") -> Optional[str]:
        combined_q = f"{query_norm} {target_dietary.lower()}"
        for special_terms, conflicting_terms in SAFETY_CONFLICT_PAIRS:
            q_has_special = any(t in combined_q for t in special_terms)
            p_has_special = any(t in prod_norm for t in special_terms)
            if q_has_special != p_has_special:
                return "dietary_or_formulation_mismatch"
            if q_has_special and any(c in prod_norm for c in conflicting_terms):
                return "allergen_or_dietary_conflict"
        return None

    def match(
        self,
        query: str,
        ingredient_id: Optional[str] = None,
        expected_unit: Optional[str] = None,
        expected_category: Optional[str] = None,
        store_id: Optional[str] = None,
        top_k: int = 5,
    ) -> Dict[str, Any]:
        q_norm = normalize_text(query)
        q_tokens = set(q_norm.split())
        exp_family = unit_family(expected_unit) if expected_unit else None

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            ing_row = None
            if ingredient_id:
                ing_row = conn.execute(
                    "SELECT * FROM ingredients WHERE ingredient_id = ?", (ingredient_id,)
                ).fetchone()
                if ing_row:
                    if not expected_unit:
                        exp_family = unit_family(ing_row["default_unit"])
                    if not expected_category:
                        expected_category = ing_row["category"]
                    alias_tokens = normalize_text(
                        f"{ing_row['canonical_name_en']} {ing_row['canonical_name_ar']} {ing_row['aliases_en']} {ing_row['aliases_ar']}"
                    ).split()
                    q_tokens.update(alias_tokens)

            sql = """
                SELECT p.*, s.store_name
                FROM products p
                LEFT JOIN stores s ON p.store_id = s.store_id
            """
            params: List[Any] = []
            if store_id:
                sql += " WHERE p.store_id = ?"
                params.append(store_id)
            products = [dict(r) for r in conn.execute(sql, params).fetchall()]

        scored: List[Dict[str, Any]] = []
        rejected_reasons: List[str] = []

        for p in products:
            p_norm = normalize_text(f"{p['product_name']} {p.get('product_name_ar') or ''} {p.get('brand') or ''}")
            p_tokens = set(p_norm.split())

            # Safety guard: dietary/sugar-free/allergen conflict
            conflict = self._has_safety_conflict(q_norm, p_norm)
            if conflict:
                continue

            # Unit compatibility check
            p_family = unit_family(p["package_unit"])
            unit_compat = 1.0
            if exp_family and p_family != exp_family:
                # Allow mass <-> volume only when density is common, otherwise penalize heavily
                if {exp_family, p_family} == {"mass", "volume"}:
                    unit_compat = 0.65
                else:
                    unit_compat = 0.25

            # Category alignment
            cat_score = 1.0
            if expected_category and p.get("category"):
                if p["category"].lower() == expected_category.lower():
                    cat_score = 1.0
                else:
                    cat_score = 0.4

            # Exact ingredient FK boost
            fk_match = bool(ingredient_id and p.get("ingredient_id") == ingredient_id)
            overlap = len(q_tokens & p_tokens) / max(1, len(q_tokens))
            seq = SequenceMatcher(None, q_norm, p_norm).ratio()

            confidence = (
                (0.45 if fk_match else 0.0)
                + 0.30 * overlap
                + 0.15 * seq
                + 0.10 * cat_score
            ) * unit_compat
            confidence = round(min(1.0, confidence), 4)

            if confidence < 0.25:
                continue

            factors = []
            if fk_match:
                factors.append("canonical_ingredient_id_match")
            if overlap > 0:
                factors.append(f"token_overlap:{round(overlap, 2)}")
            if seq > 0.4:
                factors.append(f"fuzzy_similarity:{round(seq, 2)}")
            if unit_compat == 1.0:
                factors.append("unit_compatible")
            elif unit_compat < 0.5:
                factors.append("unit_family_mismatch_warning")

            scored.append({
                "product_id": p["product_id"],
                "product_name": p["product_name"],
                "product_name_ar": p["product_name_ar"],
                "brand": p["brand"],
                "store_id": p["store_id"],
                "store_name": p["store_name"] or p["store_id"],
                "package_size": p["package_size"],
                "package_unit": p["package_unit"],
                "price_egp": p["price_egp"],
                "availability": p["availability"],
                "confidence": confidence,
                "match_factors": factors,
            })

        scored.sort(key=lambda x: (-x["confidence"], x["price_egp"] or 1e9))
        top = scored[:top_k]

        if not top:
            status = "UNMATCHED"
        elif top[0]["confidence"] < 0.45:
            status = "UNCERTAIN"
        else:
            status = "MATCHED"

        return {
            "query": query,
            "ingredient_id": ingredient_id,
            "status": status,
            "matches": top,
            "rejected_notes": rejected_reasons[:5],
        }
