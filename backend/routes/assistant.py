"""
backend/routes/assistant.py
===========================
SILLA Intelligent Cooking Assistant Route.
Fixes:
1. Preserves explicit user servings (from message or UI payload) and scales
   every ingredient quantity accurately.
2. Adds fuzzy/partial Arabic & English SQLite fallback when hybrid NLP returns
   ambiguous or low-confidence results, suggesting relevant recipes instead of
   prematurely rejecting partial dish names.
"""

import re
import sqlite3
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional

from fastapi import APIRouter

from backend.config import DB_PATH
from backend.schemas.schemas import AssistantChatRequest, AssistantChatResponse, RecipeSummary
from backend.services.db_service import get_recipe_detail
from modules.nlp.api import match_recipe
from modules.nlp.preprocessing.query_preprocessor import extract_servings_info, normalize_arabic

router = APIRouter()
DEFAULT_SERVINGS = 4


def extract_servings(text: str) -> Optional[int]:
    """Extract explicit number of people/servings from Arabic or English text."""
    val = extract_servings_info(text).get("requested_servings")
    if val is not None and int(val) > 0:
        return int(val)
    return None


def extract_budget(text: str) -> float:
    """Extracts budget amount in EGP from text if specified."""
    ar_match = re.search(r'(?:ميزانية\s*(?:حوالي\s*)?|بـ\s*|بحدود\s*)?(\d+)\s*(?:جنيه|جنيها|ج\.م|جم|ج)', text)
    if ar_match:
        try:
            val = float(ar_match.group(1))
            if val > 15:
                return val
        except ValueError:
            pass
    en_match = re.search(r'(?:budget\s*(?:of\s*)?)?(\d+)\s*(?:egp|le|pounds)', text, re.IGNORECASE)
    if en_match:
        try:
            return float(en_match.group(1))
        except ValueError:
            pass
    return 0.0


_UNIT_AR_MAP = {
    "g": "جم",
    "gram": "جم",
    "grams": "جم",
    "kg": "كجم",
    "ml": "مل",
    "l": "لتر",
    "liter": "لتر",
    "piece": "حبة",
    "pieces": "حبات",
    "pcs": "حبات",
    "tbsp": "ملعقة كبيرة",
    "tsp": "ملعقة صغيرة",
    "cup": "كوب",
    "cups": "أكواب",
    "clove": "فص",
    "cloves": "فصوص",
    "bunch": "حزمة",
    "can": "علبة",
    "pack": "عبوة",
    "slice": "شريحة",
    "slices": "شرائح",
}

_STOP_WORDS = {
    "عايز", "عاوز", "ممكن", "اعمل", "أعمل", "اطبخ", "أطبخ", "طريقه", "طريقة", "عمل",
    "وصفه", "وصفة", "اكله", "أكلة", "how", "can", "i", "make", "cook", "recipe",
    "for", "people", "persons", "servings", "ل", "لـ", "افراد", "أفراد", "اشخاص", "أشخاص",
}


def _format_qty(val: float) -> str:
    rounded = round(float(val), 1)
    if rounded == int(rounded):
        return str(int(rounded))
    return str(rounded)


def _fuzzy_recipe_fallback(query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """
    Fuzzy & prefix SQLite fallback for partial recipe names, typos, or incomplete phrases
    such as 'مكرونة بش...' or 'بشاميل' or 'bechamel'.
    """
    cleaned = normalize_arabic(query).lower()
    cleaned = re.sub(r"[^\w\s\u0600-\u06FF]", " ", cleaned)
    tokens = [t for t in cleaned.split() if len(t) >= 2 and t not in _STOP_WORDS]
    if not tokens:
        return []

    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT * FROM recipes").fetchall()]

    scored = []
    for r in rows:
        ar_norm = normalize_arabic(r.get("recipe_name_ar") or "").lower()
        en_norm = (r.get("recipe_name_en") or "").lower()
        hay = f"{ar_norm} {en_norm}"

        token_hits = 0
        prefix_bonus = 0.0
        for tok in tokens:
            if tok in hay:
                token_hits += 1
            elif any(w.startswith(tok) for w in hay.split()):
                token_hits += 1
                prefix_bonus += 0.25

        sim = max(
            SequenceMatcher(None, " ".join(tokens), ar_norm).ratio(),
            SequenceMatcher(None, " ".join(tokens), en_norm).ratio(),
        )
        score = (token_hits / len(tokens)) * 0.65 + prefix_bonus + sim * 0.35
        if token_hits > 0 or sim >= 0.48:
            scored.append((score, r))

    scored.sort(key=lambda x: -x[0])
    return [r for s, r in scored[:top_k] if s >= 0.35]


@router.post("/assistant/chat", response_model=AssistantChatResponse)
def chat_with_assistant(payload: AssistantChatRequest):
    """
    Conversational assistant for SILLA with accurate servings scaling and
    resilient partial/fuzzy recipe matching.
    """
    query = payload.message.strip()
    budget = payload.budget_egp or extract_budget(query)

    # 1. Run hybrid NLP recipe matcher
    nlp_res = match_recipe(query, top_k=3)
    msg_servings = nlp_res.get("requested_servings") or extract_servings(query)

    # 2. Preserve user's explicit servings (message > UI payload > default 4)
    if msg_servings is not None and int(msg_servings) > 0:
        servings = max(1, min(50, int(msg_servings)))
        servings_source = "message"
    elif payload.servings is not None and int(payload.servings) > 0:
        servings = max(1, min(50, int(payload.servings)))
        servings_source = "ui_selection"
    else:
        servings = DEFAULT_SERVINGS
        servings_source = "default"

    extracted = {
        "servings": servings,
        "requested_servings": msg_servings,
        "servings_source": servings_source,
        "budget_egp": budget if budget > 0 else None,
    }

    status = nlp_res.get("status")
    matched = nlp_res.get("matched_recipes", []) or []

    # 3. Fuzzy/partial fallback when NLP isn't confident or rejected partial dish names
    used_fuzzy_suggestions = False
    if status != "SUCCESS" and status != "REJECTED_OUT_OF_DOMAIN":
        fuzzy = _fuzzy_recipe_fallback(query, top_k=3)
        if fuzzy:
            matched = fuzzy
            status = "SUCCESS"
            used_fuzzy_suggestions = True

    suggested: List[RecipeSummary] = []
    actions: List[Dict[str, Any]] = []

    if status == "SUCCESS" and matched:
        top_recipe = matched[0]
        top_detail = None
        for idx, m in enumerate(matched):
            detail = get_recipe_detail(m["recipe_id"])
            if detail:
                if idx == 0:
                    top_detail = detail
                suggested.append(RecipeSummary(
                    recipe_id=detail["recipe_id"],
                    recipe_name_en=detail["recipe_name_en"],
                    recipe_name_ar=detail["recipe_name_ar"],
                    description=detail.get("description"),
                    description_ar=detail.get("description_ar"),
                    cuisine=detail.get("cuisine"),
                    category=detail.get("category"),
                    base_servings=detail.get("base_servings", 4.0),
                    prep_time_min=detail.get("prep_time_min", 15),
                    cook_time_min=detail.get("cook_time_min", 25),
                    difficulty=detail.get("difficulty", "Medium"),
                    image_url=detail.get("image_url"),
                ))

        header = (
            "أهلاً بك في سيلا! 👩‍🍳 وجدت أقرب وصفة لطلبك:"
            if used_fuzzy_suggestions
            else "أهلاً بك في سيلا! 👩‍🍳 دي وصفتنا المقترحة لطلبك:"
        )
        lines = [
            header,
            f"🍽️ {top_recipe['recipe_name_ar']} ({top_recipe['recipe_name_en']})",
            f"👥 عدد الأفراد: {servings} أفراد",
        ]
        if budget > 0:
            lines.append(f"💰 الميزانية المحددة: {budget:.0f} جنيه")

        if top_detail:
            base_servings = float(top_detail.get("base_servings") or 4.0)
            scale = servings / max(1.0, base_servings)
            ingredients = top_detail.get("ingredients") or []
            if ingredients:
                lines.append("")
                lines.append(f"المكونات والكميات لـ {servings} أفراد:")
                for ing in ingredients:
                    ing_name = ing.get("canonical_name_ar") or ing.get("original_name") or ""
                    raw_qty = float(ing.get("quantity") or 0) * scale
                    qty_str = _format_qty(raw_qty)
                    raw_unit = (ing.get("unit") or "").strip()
                    unit_ar = _UNIT_AR_MAP.get(raw_unit.lower(), raw_unit)
                    lines.append(f"• {ing_name}: {qty_str} {unit_ar}".strip())

            instructions = top_detail.get("instructions") or []
            if instructions:
                lines.append("")
                lines.append("طريقة التحضير:")
                for step_idx, step_text in enumerate(instructions, start=1):
                    clean_step = str(step_text).strip()
                    if clean_step:
                        lines.append(f"{step_idx}. {clean_step}")

        if len(suggested) > 1:
            alts = " ، ".join(s.recipe_name_ar for s in suggested[1:])
            lines.append("")
            lines.append(f"💡 وصفات أخرى قريبة من طلبك: {alts}")

        lines.append("")
        lines.append("يمكنك إضافة الوصفة إلى منظم الوجبات أو فتح صفحة الوصفة للتفاصيل الكاملة.")
        reply = "\n".join(lines)

        actions.append({
            "type": "VIEW_RECIPE",
            "recipe_id": top_recipe["recipe_id"],
            "title": f"عرض مقادير {top_recipe['recipe_name_ar']}",
        })
        actions.append({
            "type": "ADD_TO_ORGANIZER",
            "recipe_ids": [top_recipe["recipe_id"]],
            "servings": servings,
            "title": "إضافة لمنظم الوجبات",
        })

    elif status == "REJECTED_OUT_OF_DOMAIN":
        reply = (
            "أهلاً بك! أنا مساعد سيلا الذكي المخصص للطبخ، الوصفات، وتنظيم الوجبات حسب المتاح في مطبخك. 🍲\n"
            "يسعدني مساعدتك في أي أكلة بتشتهيها أو وصفة تبحث عنها بالمقادير الدقيقة!"
        )
    elif status == "REQUEST_CLARIFICATION":
        clarification = nlp_res.get("clarification_message") or "هل يمكنك توضيح اسم الأكلة أو المكونات التي ترغب في طبخها بالتحديد؟"
        reply = f"تسلم! {clarification} 🍳"
    else:
        reply = (
            "عذراً، لم أجد وصفة مطابقة تماماً لطلبك في قاعدة البيانات حالياً. "
            "جرب البحث عن أطباق مثل: كشري، مكرونة بشاميل، ملوخية بالفراخ، طاجن بامية، أو شيش طاووق! 🍲"
        )

    return AssistantChatResponse(
        reply=reply,
        suggested_recipes=suggested,
        extracted_entities=extracted,
        actions=actions,
    )
