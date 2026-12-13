"""
backend/routes/assistant.py
===========================
SILLA Intelligent Cooking & Shopping Assistant Route.
Processes conversational requests, extracts entities (servings, budget, dish),
matches recipes via NLP engine, and provides smart kitchen guidance.
"""

import re
from typing import Dict, Any, List
from fastapi import APIRouter
from backend.schemas.schemas import AssistantChatRequest, AssistantChatResponse, RecipeSummary
from modules.nlp.api import match_recipe
from modules.nlp.preprocessing.query_preprocessor import extract_servings_info
from backend.services.db_service import get_recipe_detail

router = APIRouter()
DEFAULT_SERVINGS = 4


def extract_servings(text: str) -> int:
    """Extracts number of people/servings from Arabic or English text using NLP extractor."""
    val = extract_servings_info(text).get("requested_servings")
    return int(val) if val is not None else DEFAULT_SERVINGS


def extract_budget(text: str) -> float:
    """Extracts budget amount in EGP from text if specified."""
    # Match patterns like "300 جنيه", "ميزانية 250 ج", "budget 400 egp"
    ar_match = re.search(r'(?:ميزانية\s*(?:حوالي\s*)?|بـ\s*|بحدود\s*)?(\d+)\s*(?:جنيه|جنيها|ج\.م|جم|ج)', text)
    if ar_match:
        try:
            val = float(ar_match.group(1))
            if val > 15:  # filter out small numbers that might be servings or times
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


def _format_qty(val: float) -> str:
    rounded = round(float(val), 1)
    if rounded == int(rounded):
        return str(int(rounded))
    return str(rounded)


@router.post("/assistant/chat", response_model=AssistantChatResponse)
def chat_with_assistant(payload: AssistantChatRequest):
    """
    Conversational assistant for SILLA.
    """
    query = payload.message.strip()
    budget = payload.budget_egp or extract_budget(query)

    # Match recipes using SILLA NLP (strips serving phrases so recipe matching stays accurate)
    nlp_res = match_recipe(query, top_k=3)
    msg_servings = nlp_res.get("requested_servings")

    # MVP Fixed Base Serving Size: always 4 أفراد to avoid UX mismatch
    servings = DEFAULT_SERVINGS

    extracted = {
        "servings": servings,
        "requested_servings": msg_servings,
        "servings_source": "mvp_fixed_default",
        "budget_egp": budget if budget > 0 else None,
    }

    status = nlp_res.get("status")
    matched = nlp_res.get("matched_recipes", [])

    suggested: List[RecipeSummary] = []
    actions: List[Dict[str, Any]] = []

    if status == "SUCCESS" and matched:
        top_recipe = matched[0]
        top_detail = None
        # Enrich top recipes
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

        lines = [
            "أهلاً بك في سيلا! 👩‍🍳 دي وصفتنا المقترحة لطلبك:",
            f"🍽️ {top_recipe['recipe_name_ar']} ({top_recipe['recipe_name_en']})",
        ]
        if budget > 0:
            lines.append(f"💰 الميزانية المحددة: {budget:.0f} جنيه")

        if top_detail:
            ingredients = top_detail.get("ingredients") or []
            if ingredients:
                lines.append("")
                lines.append("المكونات والكميات:")
                for ing in ingredients:
                    ing_name = ing.get("canonical_name_ar") or ing.get("original_name") or ""
                    raw_qty = float(ing.get("quantity") or 0)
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

        lines.append("")
        lines.append("تقدر الآن إضافة الوصفة للسلة لمقارنة الأسعار بين المتاجر أو فتح صفحة الوصفة للتفاصيل الكاملة.")
        reply = "\n".join(lines)

        actions.append({
            "type": "VIEW_RECIPE",
            "recipe_id": top_recipe["recipe_id"],
            "title": f"عرض مقادير {top_recipe['recipe_name_ar']}"
        })
        actions.append({
            "type": "BUILD_CART",
            "recipe_ids": [top_recipe["recipe_id"]],
            "servings": servings,
            "title": "حساب السلة ومقارنة الأسعار"
        })

    elif status == "REJECTED_OUT_OF_DOMAIN":
        reply = (
            "أهلاً بك! أنا مساعد سيلا الذكي المخصص للطبخ، والوصفات، وإدارة سلة المشتريات والميزانية في السوبرماركت. 🛒🍲\n"
            "يسعدني مساعدتك في أي أكلة بتشتهيها أو وصفة تبحث عنها بالمقادير والأسعار في مصر!"
        )
    elif status == "REQUEST_CLARIFICATION":
        clarification = nlp_res.get("clarification_message") or "هل يمكنك توضيح اسم الأكلة أو المكونات التي ترغب في طبخها بالتحديد؟"
        reply = f"تسلم! {clarification} 🍳"
    else:
        reply = (
            "عذراً، لم أجد وصفة مطابقة تماماً لطلبك في الداتابيز حالياً. "
            "جرب البحث عن أطباق شهيرة مثل: كشري، مكرونة بشاميل، ملوخية بالفراخ، طاجن بامية، أو شيش طاووق! 🍲"
        )

    return AssistantChatResponse(
        reply=reply,
        suggested_recipes=suggested,
        extracted_entities=extracted,
        actions=actions
    )
