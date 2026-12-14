import { useState, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import {
  Sparkles,
  Search,
  Plus,
  Minus,
  X,
  RotateCcw,
  UtensilsCrossed,
  ArrowRightLeft,
  Users,
} from "lucide-react";
import { useSilla } from "../context";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";

export default function RecipeRemix() {
  const { liveRecipes, liveIngredients, plan, defServ, lang } = useSilla();

  const [selectedId, setSelectedId] = useState(() => plan?.[0]?.id || "R0001");
  const [servings, setServings] = useState(defServ || 4);
  const [recipeSearch, setRecipeSearch] = useState("");
  const [ingSearch, setIngSearch] = useState("");
  const [addedIds, setAddedIds] = useState([]);
  const [removedIds, setRemovedIds] = useState([]);
  const [remixData, setRemixData] = useState(null);
  const [loading, setLoading] = useState(false);

  // Sync default recipe if user added one to plan and hasn't picked manually
  useEffect(() => {
    if (plan?.length > 0 && !selectedId) {
      setSelectedId(plan[0].id);
    }
  }, [plan, selectedId]);

  // Fetch base ingredients + alternative dish suggestions whenever selection or modifications change
  useEffect(() => {
    let active = true;
    async function loadRemix() {
      if (!selectedId) return;
      setLoading(true);
      try {
        const res = await api.remixSuggest({
          baseRecipeId: selectedId,
          addedIngredientIds: addedIds,
          removedIngredientIds: removedIds,
          servings,
          topK: 8,
        });
        if (active) setRemixData(res);
      } catch (e) {
        console.warn("Recipe remix notice:", e);
      } finally {
        if (active) setLoading(false);
      }
    }
    loadRemix();
    return () => {
      active = false;
    };
  }, [selectedId, addedIds, removedIds, servings]);

  const filteredRecipes = useMemo(() => {
    const q = recipeSearch.trim().toLowerCase();
    const pool = liveRecipes || [];
    if (!q) return pool.slice(0, 10);
    return pool
      .filter((r) =>
        `${r.en || ""} ${r.ar || ""} ${r.cuisine || ""} ${r.cat || ""}`
          .toLowerCase()
          .includes(q)
      )
      .slice(0, 12);
  }, [liveRecipes, recipeSearch]);

  const baseIngredients = remixData?.base_ingredients || [];
  const baseIngSet = useMemo(
    () => new Set(baseIngredients.map((i) => i.ingredient_id).filter(Boolean)),
    [baseIngredients]
  );

  const filteredAddIngredients = useMemo(() => {
    const q = ingSearch.trim().toLowerCase();
    const pool = (liveIngredients || []).filter(
      (i) => !baseIngSet.has(i.ingredient_id) && !addedIds.includes(i.ingredient_id)
    );
    if (!q) return pool.slice(0, 14);
    return pool
      .filter((i) =>
        `${i.canonical_name_en || ""} ${i.canonical_name_ar || ""} ${i.category || ""}`
          .toLowerCase()
          .includes(q)
      )
      .slice(0, 14);
  }, [liveIngredients, ingSearch, baseIngSet, addedIds]);

  const toggleRemoveIngredient = (ingId) => {
    if (!ingId) return;
    setRemovedIds((prev) =>
      prev.includes(ingId) ? prev.filter((x) => x !== ingId) : [...prev, ingId]
    );
  };

  const addExtraIngredient = (ingId) => {
    if (!ingId || addedIds.includes(ingId)) return;
    setAddedIds((prev) => [...prev, ingId]);
    setIngSearch("");
  };

  const removeAddedIngredient = (ingId) => {
    setAddedIds((prev) => prev.filter((x) => x !== ingId));
  };

  const selectNewDish = (rid) => {
    setSelectedId(rid);
    setAddedIds([]);
    setRemovedIds([]);
  };

  const baseRecipe = remixData?.base_recipe;
  const addedDetails = remixData?.added_ingredients || [];
  const suggestions = remixData?.suggestions || [];
  const hasModifications = addedIds.length > 0 || removedIds.length > 0;

  return (
    <section className="page sp-page">
      <div className="sp-header">
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <span className="page-icon-pill">
            <ArrowRightLeft size={24} strokeWidth={2.2} color="#fff" />
          </span>
          <div>
            <h1 className="h1" style={{ margin: 0 }}>
              {lang === "ar" ? "معدّل الوصفات بالمكونات" : "SILLA Recipe Remix & Ingredient Explorer"}
            </h1>
            <p className="muted" style={{ margin: "2px 0 0", fontSize: "0.92rem" }}>
              {lang === "ar"
                ? "اختر أي أكلة لتظهر مقاديرها، زوّد مكون أو شيل مكون وسنرشح لك أكلات بديلة تناسب تعديلاتك فوراً"
                : "Pick any dish to inspect its ingredients, add or remove items, and discover matching alternative recipes"}
            </p>
          </div>
        </div>

        {hasModifications && (
          <button
            type="button"
            className="btn sm ghost"
            onClick={() => {
              setAddedIds([]);
              setRemovedIds([]);
            }}
          >
            <RotateCcw size={14} />
            {lang === "ar" ? "إعادة ضبط التعديلات" : "Reset Changes"}
          </button>
        )}
      </div>

      {/* Step 1: Select Dish + Servings */}
      <div className="card" style={{ marginBottom: "1.2rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px", marginBottom: "0.7rem" }}>
          <h2 style={{ margin: 0, fontSize: "1.1rem" }}>
            <UtensilsCrossed size={17} style={{ verticalAlign: "middle", marginInlineEnd: "6px" }} />
            {lang === "ar" ? "1. اختر الأكلة" : "1. Choose a Dish"}
          </h2>

          <div className="stepper">
            <Users size={15} color="var(--green)" />
            <button type="button" onClick={() => setServings((s) => Math.max(1, s - 1))} aria-label="Fewer servings">
              <Minus size={12} />
            </button>
            <b>{servings} {lang === "ar" ? "أفراد" : "srv"}</b>
            <button type="button" onClick={() => setServings((s) => Math.min(20, s + 1))} aria-label="More servings">
              <Plus size={12} />
            </button>
          </div>
        </div>

        <div style={{ position: "relative", maxWidth: "460px" }}>
          <input
            type="search"
            className="search"
            style={{ maxWidth: "100%", margin: "0 0 10px", paddingInlineStart: "2.5rem" }}
            value={recipeSearch}
            onChange={(e) => setRecipeSearch(e.target.value)}
            placeholder={lang === "ar" ? "ابحث عن أي أكلة (مكرونة بشاميل، كشري، ملوخية...)" : "Search any dish (Béchamel, Koshari, Molokhia...)"}
          />
          <Search size={16} color="var(--green)" style={{ position: "absolute", top: "13px", insetInlineStart: "14px", pointerEvents: "none" }} />
        </div>

        <div className="chips">
          {filteredRecipes.map((r) => (
            <button
              key={r.id}
              type="button"
              className={`chip ${selectedId === r.id ? "on" : ""}`}
              style={{ fontSize: "0.84rem", padding: "5px 12px" }}
              onClick={() => selectNewDish(r.id)}
            >
              {lang === "ar" ? r.ar : r.en}
            </button>
          ))}
        </div>
      </div>

      {/* Step 2: Base Recipe Ingredients (Remove) + Add Extra Ingredients */}
      <div className="sp-two-col" style={{ marginBottom: "1.6rem" }}>
        <div className="note">
          <h2 style={{ marginTop: 0, fontSize: "1.1rem" }}>
            {lang === "ar"
              ? `2. مقادير: ${baseRecipe?.recipe_name_ar || "..."}`
              : `2. Ingredients: ${baseRecipe?.recipe_name_en || "..."}`}
          </h2>
          <p className="muted" style={{ fontSize: "0.84rem", marginTop: 0 }}>
            {lang === "ar"
              ? "اضغط (شيل) أمام أي مكون لا تريده في الأكلة البديلة:"
              : "Click Remove next to any ingredient you want to exclude:"}
          </p>

          <ul className="list">
            {baseIngredients.map((ing, idx) => {
              const isRemoved = ing.removed;
              return (
                <li
                  key={ing.ingredient_id || idx}
                  style={{ opacity: isRemoved ? 0.45 : 1, alignItems: "center", gap: "8px" }}
                >
                  <span style={{ textDecoration: isRemoved ? "line-through" : "none" }}>
                    <b>{lang === "ar" ? ing.name_ar : ing.name_en}</b>{" "}
                    <small className="muted">({ing.quantity} {ing.unit})</small>
                  </span>
                  {ing.ingredient_id && (
                    <button
                      type="button"
                      className={`btn sm ${isRemoved ? "" : "ghost"}`}
                      onClick={() => toggleRemoveIngredient(ing.ingredient_id)}
                      style={{ padding: "3px 10px", fontSize: "0.78rem" }}
                    >
                      {isRemoved
                        ? lang === "ar" ? "تراجع" : "Undo"
                        : lang === "ar" ? "شيل" : "Remove"}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0, fontSize: "1.1rem" }}>
            <Plus size={17} style={{ verticalAlign: "middle", marginInlineEnd: "6px" }} />
            {lang === "ar" ? "زوّد مكونات إضافية" : "Add Extra Ingredients"}
          </h2>
          <p className="muted" style={{ fontSize: "0.84rem", marginTop: 0 }}>
            {lang === "ar"
              ? "اختر مكوناً تريد إضافته وسنجد لك أكلات تجمعه مع باقي المقادير:"
              : "Pick ingredients to add and SILLA will find dishes that combine them:"}
          </p>

          {addedDetails.length > 0 && (
            <div className="chips" style={{ marginBottom: "10px" }}>
              {addedDetails.map((ad) => (
                <span
                  key={ad.ingredient_id}
                  className="chip on"
                  style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.82rem" }}
                >
                  + {lang === "ar" ? ad.name_ar : ad.name_en}
                  <button
                    type="button"
                    onClick={() => removeAddedIngredient(ad.ingredient_id)}
                    style={{ background: "none", border: 0, color: "#fff", cursor: "pointer", padding: 0, display: "inline-flex" }}
                    aria-label="Remove added ingredient"
                  >
                    <X size={13} />
                  </button>
                </span>
              ))}
            </div>
          )}

          <input
            type="search"
            className="search"
            style={{ maxWidth: "100%", margin: "0 0 10px" }}
            value={ingSearch}
            onChange={(e) => setIngSearch(e.target.value)}
            placeholder={lang === "ar" ? "ابحث عن مكون لإضافته (جبنة، مشروم، فلفل، دجاج...)" : "Search ingredient to add (cheese, mushroom, chicken...)"}
          />

          <div className="chips">
            {filteredAddIngredients.map((ing) => (
              <button
                key={ing.ingredient_id}
                type="button"
                className="chip"
                style={{ fontSize: "0.8rem", padding: "4px 10px" }}
                onClick={() => addExtraIngredient(ing.ingredient_id)}
              >
                + {lang === "ar" ? ing.canonical_name_ar : ing.canonical_name_en}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Step 3: Suggested Alternative Dishes */}
      <div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px", marginBottom: "0.8rem" }}>
          <h2 style={{ margin: 0, display: "flex", alignItems: "center", gap: "8px" }}>
            <Sparkles size={20} color="var(--gold)" />
            {hasModifications
              ? lang === "ar"
                ? "أكلات بديلة مقترحة حسب تعديلاتك"
                : "Suggested Alternative Dishes for Your Custom Mix"
              : lang === "ar"
              ? "أكلات قريبة في المكونات (جرّب تزود أو تشيل مكون فوق)"
              : "Similar Dishes (Add or Remove Ingredients Above to Remix)"}
          </h2>
          {loading && <span className="muted">{lang === "ar" ? "جاري البحث..." : "Finding matches..."}</span>}
        </div>

        {suggestions.length === 0 ? (
          <div className="card">
            <p className="muted" style={{ margin: 0 }}>
              {lang === "ar"
                ? "لم نجد أكلة مطابقة لكل القيود الحالية؛ جرب إزالة أحد المكونات المضافة أو التراجع عن الحذف."
                : "No recipe matched all current constraints; try adjusting your added or removed ingredients."}
            </p>
          </div>
        ) : (
          <div className="sp-store-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}>
            {suggestions.map((sug) => (
              <div key={sug.recipe_id} className="card" style={{ display: "flex", flexDirection: "column", gap: "9px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
                  <span className="sp-badge sp-badge--verified">
                    {sug.match_pct}% {lang === "ar" ? "تطابق" : "match"}
                  </span>
                  {sug.added_matched_count > 0 && (
                    <span className="sp-badge sp-badge--recent">
                      +{sug.added_matched_count} {lang === "ar" ? "مكون مضاف" : "added matched"}
                    </span>
                  )}
                </div>

                <Link to={`/recipe/${sug.recipe_id}`} style={{ textDecoration: "none", display: "block" }}>
                  <RecipeCover
                    recipe={{
                      id: sug.recipe_id,
                      recipe_name_en: sug.recipe_name_en,
                      recipe_name_ar: sug.recipe_name_ar,
                      category: sug.category,
                      cuisine: sug.cuisine,
                      prep_time_min: sug.prep_time_min,
                      cook_time_min: sug.cook_time_min,
                      difficulty: sug.difficulty,
                      servings: sug.servings,
                    }}
                    lang={lang}
                    density="compact"
                  />
                </Link>

                <div className="muted" style={{ fontSize: "0.8rem" }}>
                  {sug.included_added_ar?.length > 0 && (
                    <div style={{ color: "#065f46", fontWeight: 700, marginBottom: "2px" }}>
                      {lang === "ar" ? "تحتوي على إضافتك:" : "Includes your addition:"}{" "}
                      {(lang === "ar" ? sug.included_added_ar : sug.included_added_en).join("، ")}
                    </div>
                  )}
                  <div>
                    {lang === "ar" ? "مكونات مشتركة:" : "Shared:"}{" "}
                    {(lang === "ar" ? sug.matched_ingredients_ar : sug.matched_ingredients_en).join("، ")}
                  </div>
                </div>

                <div style={{ display: "flex", gap: "6px", marginTop: "auto" }}>
                  <button
                    type="button"
                    className="btn sm ghost"
                    onClick={() => selectNewDish(sug.recipe_id)}
                  >
                    {lang === "ar" ? "استخدم كأكلة أساسية" : "Remix This"}
                  </button>
                  <Link to={`/recipe/${sug.recipe_id}`} className="btn sm" style={{ marginInlineStart: "auto" }}>
                    {lang === "ar" ? "عرض الوصفة" : "View Recipe"}
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
