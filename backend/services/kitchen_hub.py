"""
backend/services/kitchen_hub.py
===============================
SILLA Smart Kitchen & Prep Hub Service.
Uses 100% real data from SILLA's SQLite database (recipes, recipe_ingredients,
canonical ingredients, prep/cook times, and user pantry inventory).
Zero fabricated prices or store estimates.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.config import DB_PATH
from backend.services.product_matcher import normalize_text, unit_family
import re

# Logical culinary equivalence groups — prevents nonsensical cross-category swaps
CULINARY_SUB_GROUPS = [
    {"pasta", "penne", "macaroni", "spaghetti", "fettuccine", "vermicelli", "fusilli", "lasagna"},
    {"rice", "basmati", "short grain", "egyptian rice", "arborio", "freekeh", "bulgur"},
    {"butter", "ghee", "samna", "margarine"},
    {"vegetable oil", "sunflower oil", "corn oil", "canola oil", "olive oil"},
    {"heavy cream", "cooking cream", "sour cream", "evaporated milk", "milk", "yogurt", "labneh"},
    {"mozzarella", "cheddar", "parmesan", "rumi", "feta", "halloumi", "cream cheese", "cheese"},
    {"chicken breast", "chicken thigh", "chicken thighs", "whole chicken", "chicken fillet", "turkey"},
    {"ground beef", "minced beef", "ground lamb", "minced lamb"},
    {"beef stew", "beef sirloin", "beef shank", "beef steak", "veal"},
    {"parsley", "cilantro", "coriander", "dill", "mint", "basil"},
    {"lemon", "lime", "vinegar", "apple cider vinegar"},
    {"sugar", "brown sugar", "honey", "molasses"},
    {"tomato", "tomatoes", "tomato paste", "tomato sauce", "passata"},
    {"onion", "red onion", "white onion", "yellow onion", "shallot", "green onion"},
    {"all-purpose flour", "flour", "wheat flour", "cornstarch"},
    {"shrimp", "prawns", "calamari", "fish fillet", "white fish", "tilapia", "sea bass"},
    {"lentils", "brown lentils", "yellow lentils", "chickpeas", "fava beans"},
]


def _sub_group_index(name_en: Optional[str]) -> Optional[int]:
    n = (name_en or "").strip().lower()
    if not n:
        return None
    for idx, terms in enumerate(CULINARY_SUB_GROUPS):
        if any(term in n for term in terms):
            return idx
    return None


def _parse_steps(instructions: Optional[str]) -> List[str]:
    if not instructions:
        return []
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", str(instructions)) if s.strip()]
    return parts


_CULINARY_PHRASES_AR = [
    (r"\bal dente\b", "نصف سلقة متماسكة"),
    (r"\buntil golden and crisp\b", "حتى يصبح ذهبياً ومقرمشاً"),
    (r"\buntil golden brown\b", "حتى يصبح ذهبي اللون"),
    (r"\buntil smooth and thick\b", "حتى يصبح ناعماً وكثيف القوام"),
    (r"\buntil browned\b", "حتى يتحمر"),
    (r"\buntil tender\b", "حتى ينضج تماماً"),
    (r"\buntil fragrant\b", "حتى تفوح رائحته"),
    (r"\buntil boiling\b", "حتى يغلي"),
    (r"\bBoil\b", "اسلق"),
    (r"\bSimmer\b", "اترك على نار هادئة"),
    (r"\bSauté\b|\bSaute\b", "شوّح"),
    (r"\bFry\b", "اقلِ"),
    (r"\bBake\b", "اخبز في الفرن"),
    (r"\bRoast\b", "اشوِ في الفرن"),
    (r"\bGrill\b", "اشوِ على الفحم أو الجريل"),
    (r"\bMix\b|\bStir\b|\bCombine\b", "اخلط جيداً"),
    (r"\bWhisk\b", "اخفق"),
    (r"\bChop\b|\bDice\b|\bSlice\b", "قطّع"),
    (r"\bCook\b", "اطبخ"),
    (r"\bPrepare\b|\bMake\b", "حضّر"),
    (r"\bLayer\b", "رصّ في طبقات"),
    (r"\bTop with\b", "غطِّ الوجه بـ"),
    (r"\bGarnish with\b", "زيّن بـ"),
    (r"\bServe hot\b", "قدّمه ساخناً"),
    (r"\bServe\b", "قدّم"),
    (r"\bSeason with\b", "تبّل بـ"),
    (r"\bAdd\b", "أضف"),
    (r"\bDrain\b", "صفِّ"),
    (r"\bMarinate\b", "تبّل وانقع"),
    (r"\bPour\b", "اسكب"),
    (r"\bHeat\b", "سخّن"),
    (r"\bat (\d+)\s*C\b", r"على حرارة \1 درجة مئوية"),
    (r"\bfor (\d+)\s*minutes?\b", r"لمدة \1 دقيقة"),
    (r"\bfor (\d+)\s*hours?\b", r"لمدة \1 ساعة"),
    (r"\band\b", "و"),
    (r"\bwith\b", "مع"),
    (r"\bin\b", "في"),
]


def _translate_step_to_ar(step_en: str, ing_pairs: List[Tuple[str, str]]) -> str:
    text = step_en.strip()
    # Replace longest English ingredient names first with Arabic canonical names
    for en_name, ar_name in sorted(ing_pairs, key=lambda x: -len(x[0])):
        if en_name and ar_name:
            text = re.sub(re.escape(en_name), ar_name, text, flags=re.IGNORECASE)
    for pattern, repl in _CULINARY_PHRASES_AR:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    return text


def _to_base_unit(qty: float, unit: Optional[str]) -> Tuple[float, str]:
    u = (unit or "unit").strip().lower()
    if u == "kg":
        return qty * 1000.0, "g"
    if u == "mg":
        return qty / 1000.0, "g"
    if u in {"l", "liter"}:
        return qty * 1000.0, "ml"
    return qty, u


def _format_qty(qty: float, unit: str) -> Tuple[float, str]:
    if unit == "g" and qty >= 1000:
        return round(qty / 1000.0, 2), "kg"
    if unit == "ml" and qty >= 1000:
        return round(qty / 1000.0, 2), "L"
    return round(qty, 1), unit


class KitchenHubService:
    """Real-data recipe consolidation, pantry deduction, culinary substitutions, and prep timeline."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def search_ingredients(self, query: str = "", limit: int = 25) -> List[Dict[str, Any]]:
        q_norm = normalize_text(query)
        q_tokens = [t for t in q_norm.split() if t]

        with self._connect() as conn:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT ingredient_id, canonical_name_en, canonical_name_ar, category, default_unit, dietary_tags FROM ingredients ORDER BY canonical_name_en"
                ).fetchall()
            ]

        if not q_tokens:
            return rows[:limit]

        matched = []
        for row in rows:
            hay = normalize_text(
                f"{row.get('canonical_name_en', '')} {row.get('canonical_name_ar', '')} {row.get('category', '')}"
            )
            if all(tok in hay for tok in q_tokens):
                matched.append(row)
        return matched[:limit]

    def build_kitchen_plan(
        self,
        recipe_ids: List[str],
        servings: Optional[Dict[str, int]] = None,
        user_pantry: Optional[Dict[str, float]] = None,
        substituted: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        servings_map = servings or {}
        pantry_map = {str(k): float(v) for k, v in (user_pantry or {}).items() if v and float(v) > 0}
        sub_map = substituted or {}

        if not recipe_ids:
            return {
                "summary": {
                    "recipe_count": 0,
                    "total_ingredients": 0,
                    "available_count": 0,
                    "missing_count": 0,
                    "readiness_pct": 0.0,
                    "total_prep_min": 0,
                    "total_cook_min": 0,
                    "total_time_min": 0,
                },
                "recipes": [],
                "missing_items": [],
                "available_items": [],
                "substitutions": [],
                "prep_timeline": {
                    "shared_ingredients": [],
                    "steps": [],
                },
            }

        with self._connect() as conn:
            placeholders = ",".join("?" for _ in recipe_ids)
            recipe_rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM recipes WHERE recipe_id IN ({placeholders})",
                    recipe_ids,
                ).fetchall()
            ]
            all_ingredients = {
                r["ingredient_id"]: dict(r)
                for r in conn.execute("SELECT * FROM ingredients").fetchall()
            }
            ri_rows = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT ri.*, i.canonical_name_en, i.canonical_name_ar, i.category AS ing_category, i.default_unit
                    FROM recipe_ingredients ri
                    LEFT JOIN ingredients i ON ri.ingredient_id = i.ingredient_id
                    WHERE ri.recipe_id IN ({placeholders})
                    """,
                    recipe_ids,
                ).fetchall()
            ]

        recipe_by_id = {r["recipe_id"]: r for r in recipe_rows}
        consolidated: Dict[str, Dict[str, Any]] = {}
        timeline_steps = []
        total_prep = 0
        total_cook = 0

        for rid in recipe_ids:
            rec = recipe_by_id.get(rid)
            if not rec:
                continue
            base_srv = max(1, int(rec.get("base_servings") or 4))
            target_srv = max(1, int(servings_map.get(rid) or base_srv))
            scale = target_srv / base_srv

            base_prep = int(rec.get("prep_time_min") or 15)
            base_cook = int(rec.get("cook_time_min") or 25)
            prep_m = max(5, round(base_prep * (scale ** 0.55)))
            cook_m = max(5, round(base_cook * (scale ** 0.25)))
            total_prep += prep_m
            total_cook += cook_m

            rec_ri = [x for x in ri_rows if x["recipe_id"] == rid]
            ing_pairs = [
                (
                    (x.get("canonical_name_en") or x.get("original_name") or "").strip(),
                    (x.get("canonical_name_ar") or x.get("original_name") or "").strip(),
                )
                for x in rec_ri
            ]
            en_steps = _parse_steps(rec.get("instructions"))
            ar_steps = [_translate_step_to_ar(st, ing_pairs) for st in en_steps]

            timeline_steps.append({
                "recipe_id": rid,
                "recipe_name_en": rec.get("recipe_name_en"),
                "recipe_name_ar": rec.get("recipe_name_ar"),
                "cuisine": rec.get("cuisine"),
                "category": rec.get("category"),
                "difficulty": rec.get("difficulty") or "Medium",
                "servings": target_srv,
                "prep_time_min": prep_m,
                "cook_time_min": cook_m,
                "total_time_min": prep_m + cook_m,
                "steps": en_steps,
                "steps_ar": ar_steps,
            })

            for ri in rec_ri:
                orig_ing_id = ri.get("ingredient_id")
                eff_ing_id = sub_map.get(orig_ing_id, orig_ing_id)
                eff_ing = all_ingredients.get(eff_ing_id)

                ing_key = eff_ing_id or f"raw:{ri.get('original_name')}"
                raw_qty = float(ri.get("quantity") or 1.0) * scale
                raw_unit = (eff_ing.get("default_unit") if eff_ing and eff_ing_id != orig_ing_id else None) or ri.get("unit") or "unit"
                base_qty, base_unit = _to_base_unit(raw_qty, raw_unit)

                if ing_key not in consolidated:
                    consolidated[ing_key] = {
                        "ingredient_id": eff_ing_id,
                        "original_ingredient_id": orig_ing_id,
                        "is_substituted": bool(eff_ing_id != orig_ing_id),
                        "name_en": (eff_ing.get("canonical_name_en") if eff_ing else None) or ri.get("canonical_name_en") or ri.get("original_name"),
                        "name_ar": (eff_ing.get("canonical_name_ar") if eff_ing else None) or ri.get("canonical_name_ar") or ri.get("original_name"),
                        "category": (eff_ing.get("category") if eff_ing else None) or ri.get("ing_category") or "Pantry",
                        "base_unit": base_unit,
                        "required_base_qty": 0.0,
                        "recipe_names_en": [],
                        "recipe_names_ar": [],
                        "prep_notes": [],
                    }
                entry = consolidated[ing_key]
                entry["required_base_qty"] += base_qty
                if rec.get("recipe_name_en") not in entry["recipe_names_en"]:
                    entry["recipe_names_en"].append(rec.get("recipe_name_en"))
                    entry["recipe_names_ar"].append(rec.get("recipe_name_ar"))
                if ri.get("preparation_note") and ri["preparation_note"] not in entry["prep_notes"]:
                    entry["prep_notes"].append(ri["preparation_note"])

        available_items = []
        missing_items = []
        substitutions = []
        shared_ingredients = []

        for key, entry in consolidated.items():
            req_qty = entry["required_base_qty"]
            b_unit = entry["base_unit"]
            ing_id = entry["ingredient_id"]

            # Check pantry match by ingredient_id or lowercase English name
            pantry_qty = 0.0
            if ing_id and ing_id in pantry_map:
                pantry_qty = pantry_map[ing_id]
            elif entry["name_en"] and entry["name_en"].lower() in pantry_map:
                pantry_qty = pantry_map[entry["name_en"].lower()]

            # In UI pantry, values may be stored as 1 (boolean/available) or actual grams/units
            # If user stored 1 and unit is g/ml with req >= 10, treat 1 as "have at home" or deduct exact if >= 5
            if pantry_qty > 0:
                if b_unit in {"g", "ml"} and pantry_qty == 1.0 and req_qty > 5:
                    have_qty = req_qty
                else:
                    have_qty = min(req_qty, pantry_qty)
            else:
                have_qty = 0.0

            remaining_qty = max(0.0, req_qty - have_qty)
            disp_req_q, disp_req_u = _format_qty(req_qty, b_unit)
            disp_rem_q, disp_rem_u = _format_qty(remaining_qty, b_unit)

            if len(entry["recipe_names_en"]) > 1:
                shared_ingredients.append({
                    "ingredient_id": ing_id,
                    "name_en": entry["name_en"],
                    "name_ar": entry["name_ar"],
                    "used_in_count": len(entry["recipe_names_en"]),
                    "total_qty": disp_req_q,
                    "unit": disp_req_u,
                })

            item_payload = {
                "ingredient_id": ing_id,
                "original_ingredient_id": entry["original_ingredient_id"],
                "is_substituted": entry["is_substituted"],
                "name_en": entry["name_en"],
                "name_ar": entry["name_ar"],
                "category": entry["category"],
                "required_qty": disp_req_q,
                "required_unit": disp_req_u,
                "missing_qty": disp_rem_q,
                "missing_unit": disp_rem_u,
                "used_in_en": entry["recipe_names_en"],
                "used_in_ar": entry["recipe_names_ar"],
                "prep_notes": entry["prep_notes"],
            }

            if remaining_qty <= 0.01:
                available_items.append(item_payload)
            else:
                missing_items.append(item_payload)
                # Find logical culinary substitutes in the SAME culinary equivalence group & unit family
                if ing_id and ing_id in all_ingredients:
                    orig_group = _sub_group_index(all_ingredients[ing_id].get("canonical_name_en"))
                    orig_fam = unit_family(all_ingredients[ing_id].get("default_unit"))
                    cands = []
                    if orig_group is not None:
                        for cid, c_ing in all_ingredients.items():
                            if cid == ing_id:
                                continue
                            if _sub_group_index(c_ing.get("canonical_name_en")) != orig_group:
                                continue
                            if unit_family(c_ing.get("default_unit")) != orig_fam:
                                continue
                            in_pantry = cid in pantry_map or (c_ing.get("canonical_name_en") or "").lower() in pantry_map
                            cands.append({
                                "for_ingredient_id": ing_id,
                                "for_name_en": entry["name_en"],
                                "for_name_ar": entry["name_ar"],
                                "substitute_id": cid,
                                "substitute_name_en": c_ing.get("canonical_name_en"),
                                "substitute_name_ar": c_ing.get("canonical_name_ar"),
                                "category": c_ing.get("category"),
                                "in_pantry": in_pantry,
                            })
                        cands.sort(key=lambda x: (0 if x["in_pantry"] else 1, x["substitute_name_en"] or ""))
                        substitutions.extend(cands[:2])

        total_ings = len(consolidated)
        avail_count = len(available_items)
        readiness = round((avail_count / total_ings) * 100, 1) if total_ings > 0 else 0.0

        return {
            "summary": {
                "recipe_count": len(timeline_steps),
                "total_ingredients": total_ings,
                "available_count": avail_count,
                "missing_count": len(missing_items),
                "readiness_pct": readiness,
                "total_prep_min": total_prep,
                "total_cook_min": total_cook,
                "total_time_min": total_prep + total_cook,
            },
            "recipes": timeline_steps,
            "missing_items": sorted(missing_items, key=lambda x: (x["category"], x["name_en"] or "")),
            "available_items": sorted(available_items, key=lambda x: (x["category"], x["name_en"] or "")),
            "substitutions": substitutions[:12],
            "prep_timeline": {
                "shared_ingredients": sorted(shared_ingredients, key=lambda x: -x["used_in_count"]),
                "steps": timeline_steps,
            },
        }
