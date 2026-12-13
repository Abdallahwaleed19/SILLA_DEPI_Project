import { useState, useEffect, useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Plus, Minus, ShoppingCart, Check, Clock, Users, Flame, Utensils, Play, Pause, RotateCcw, Sparkles } from "lucide-react";
import { useSilla } from "../context";
import { P, RECIPES } from "../data";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";
import FlavorDNA from "../components/FlavorDNA";
import IngredientConstellation from "../components/IngredientConstellation";
import { getRecipeTheme } from "../utils/recipeThemes";
import { findSimilarFlavorRecipes } from "../utils/flavorDNA";

export default function RecipeDetail() {
  const { id } = useParams();
  const { name, defServ, pantry, addRecipe, setServ, plan, lang, liveRecipes } = useSilla();

  const [dbRecipe, setDbRecipe] = useState(null);
  const [loading, setLoading] = useState(true);
  const [activeStep, setActiveStep] = useState(0);
  const [checkedIngs, setCheckedIngs] = useState({});
  const [timerSec, setTimerSec] = useState(600);
  const [timerRunning, setTimerRunning] = useState(false);

  useEffect(() => {
    if (!timerRunning) return;
    const idInt = setInterval(() => {
      setTimerSec((s) => {
        if (s <= 1) {
          setTimerRunning(false);
          return 0;
        }
        return s - 1;
      });
    }, 1000);
    return () => clearInterval(idInt);
  }, [timerRunning]);

  const formatTimer = (sec) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  // Fallback local recipe
  const localR = RECIPES.find((x) => x.id === id);

  const [n, setN] = useState(plan.find((x) => x.id === id)?.servings ?? defServ);

  useEffect(() => {
    let mounted = true;
    async function fetchDetail() {
      try {
        const data = await api.getRecipe(id);
        if (mounted && data) {
          setDbRecipe(data);
        }
      } catch (e) {
        console.warn("Using local recipe detail:", e);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    fetchDetail();
    return () => {
      mounted = false;
    };
  }, [id]);

  const r = dbRecipe || localR;
  const theme = useMemo(() => getRecipeTheme(r), [r]);
  const catalog = useMemo(() => (liveRecipes.length > 0 ? liveRecipes : RECIPES), [liveRecipes]);
  const similarFlavors = useMemo(
    () => (r ? findSimilarFlavorRecipes(r, catalog, 4) : []),
    [r, catalog]
  );

  if (!r && !loading) {
    return (
      <section className="page">
        <p>
          {lang === "ar" ? "الوصفة غير موجودة." : "Recipe not found."}{" "}
          <Link to="/recipes">{lang === "ar" ? "العودة لكتاب الوصفات" : "Back to the recipe book"}</Link>
        </p>
      </section>
    );
  }

  if (loading) {
    return (
      <section className="page" style={{ textAlign: "center", padding: "4rem" }}>
        <p className="script" style={{ fontSize: "1.8rem" }}>
          {lang === "ar" ? "الشيف بيحضر مقادير الوصفة..." : "Chef is preparing recipe ingredients..."}
        </p>
      </section>
    );
  }

  const add = () => {
    addRecipe(id);
    setServ(id, n);
  };
  const added = plan.some((x) => x.id === id);

  const title = lang === "ar" ? r.recipe_name_ar || r.ar : r.recipe_name_en || r.en;
  const baseServings = r.base_servings || r.servings || 4;
  const prep = r.prep_time_min || r.prep || 15;
  const cook = r.cook_time_min || r.cook || 25;
  const totalTime = prep + cook;

  // Build ingredients list from backend or local
  const ingredientsList = r.ingredients
    ? r.ingredients.map((ing) => {
        const scaledQty = Math.round(((ing.quantity || 1) * n) / baseServings * 10) / 10;
        const ingName = lang === "ar" ? ing.canonical_name_ar || ing.original_name : ing.canonical_name_en || ing.original_name;
        const isAtHome = Boolean(
          pantry && (pantry[ing.ingredient_id] || pantry[ing.original_name?.toLowerCase()])
        );
        return {
          id: ing.ingredient_id || ing.original_name,
          name: ingName,
          quantity: scaledQty,
          unit: ing.unit || "g",
          isAtHome,
        };
      })
    : Object.entries(r.ing || {}).map(([k, q]) => ({
        id: k,
        name: name(P[k]) || k,
        quantity: Math.round((q * n) / baseServings),
        unit: P[k]?.unit || "g",
        isAtHome: Boolean(pantry && pantry[k]),
      }));

  const instructionsList =
    r.instructions && r.instructions.length > 0
      ? r.instructions
      : r.steps || [
          "Sauté aromatics in a hot pan.",
          "Add main ingredients and simmer until tender.",
          "Season to taste and serve hot with fresh bread.",
        ];

  return (
    <section className="page detail">
      <Link
        to="/recipes"
        className="muted"
        style={{ display: "inline-flex", alignItems: "center", gap: "4px", marginBottom: "1rem" }}
      >
        <ChevronLeft size={16} />
        {lang === "ar" ? "العودة لكتاب الوصفات" : "Back to Recipe Book"}
      </Link>

      <div className="detail-hero-grid">
        <div className="detail-hero-cover-wrap">
          <RecipeCover recipe={r} lang={lang} density="hero" showArrow={false} />
        </div>
        <div style={{ flex: 1, minWidth: "280px" }}>
          <h1 className="h1" style={{ margin: "0 0 0.5rem" }}>
            {title}
          </h1>

          <p className="muted" style={{ margin: "0 0 1rem", fontSize: "1rem" }}>
            {r.category || r.cat} · {r.cuisine || "Egyptian"}
          </p>

          {/* Time & Servings Info Chips */}
          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", margin: "1rem 0" }}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                background: "var(--blue)",
                padding: "6px 14px",
                borderRadius: "12px",
                fontWeight: 700,
                color: "var(--green)",
              }}
            >
              <Clock size={16} />
              {lang === "ar"
                ? `جاهزة في ${totalTime} دقيقة (تحضير: ${prep} د + طهي: ${cook} د)`
                : `Ready in ${totalTime} mins (Prep: ${prep}m, Cook: ${cook}m)`}
            </span>

            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                background: "var(--sage)",
                padding: "6px 14px",
                borderRadius: "12px",
                fontWeight: 700,
                color: "var(--green)",
              }}
            >
              <Flame size={16} />
              {lang === "ar" ? `مستوى الصعوبة: ${r.difficulty || "متوسطة"}` : `Difficulty: ${r.difficulty || "Medium"}`}
            </span>

            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                background: "#fff",
                border: "1.5px solid var(--green)",
                padding: "6px 14px",
                borderRadius: "12px",
                fontWeight: 700,
                color: "var(--green)",
              }}
            >
              <Utensils size={16} />
              {lang === "ar" ? `${ingredientsList.length} مكونات مطلوبة` : `${ingredientsList.length} ingredients required`}
            </span>
          </div>

          {/* Servings Stepper */}
          <div className="row" style={{ marginTop: "1.2rem" }}>
            <span style={{ fontWeight: 700, display: "inline-flex", alignItems: "center", gap: "6px" }}>
              <Users size={18} color="var(--green)" />
              {lang === "ar" ? "اضبط كمية المقادير لعدد الأفراد:" : "Scale ingredients for servings:"}
            </span>
            <div className="stepper">
              <button
                aria-label="Fewer servings"
                onClick={() => setN(Math.max(1, n - 1))}
                style={{ display: "inline-flex", alignItems: "center", justifyContent: "center" }}
              >
                <Minus size={14} />
              </button>
              <b style={{ fontSize: "1.1rem" }}>{n}</b>
              <button
                aria-label="More servings"
                onClick={() => setN(n + 1)}
                style={{ display: "inline-flex", alignItems: "center", justifyContent: "center" }}
              >
                <Plus size={14} />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* SILLA Flavor DNA & Ingredient Constellation */}
      <div className="flavor-identity-grid">
        <FlavorDNA recipe={r} lang={lang} variant="full" />
        <IngredientConstellation
          ingredients={ingredientsList}
          lang={lang}
          accentColor={theme.palette.accent}
        />
      </div>

      {/* Ingredients & Interactive Cooking Mode */}
      <div className="cols" style={{ marginTop: "2rem" }}>
        <div className="note">
          <h2>{lang === "ar" ? `المقادير الدقيقة (${ingredientsList.length})` : `Ingredients (${ingredientsList.length})`}</h2>
          <ul className="list">
            {ingredientsList.map((item, idx) => (
              <li key={idx} style={{ padding: "0.5rem 0", opacity: checkedIngs[idx] ? 0.5 : 1 }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={Boolean(checkedIngs[idx])}
                    onChange={() => setCheckedIngs((c) => ({ ...c, [idx]: !c[idx] }))}
                  />
                  <span style={{ textDecoration: checkedIngs[idx] ? "line-through" : "none" }}>
                    <b>{item.name}</b>{" "}
                    {item.isAtHome && (
                      <small className="ok" style={{ display: "inline-flex", alignItems: "center", gap: "2px", marginInlineStart: "6px" }}>
                        <Check size={12} /> {lang === "ar" ? "متوفر في مطبخك" : "at home"}
                      </small>
                    )}
                  </span>
                </label>
                <span style={{ fontWeight: 600 }}>
                  {item.quantity} {item.unit}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div className="note">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
            <h2 style={{ margin: 0 }}>{lang === "ar" ? "وضع الطبخ التفاعلي" : "Interactive Cooking Mode"}</h2>
            <span className="badge" style={{ background: "var(--sage)" }}>
              {activeStep + 1} / {instructionsList.length}
            </span>
          </div>

          {/* Local Kitchen Timer (no backend calls) */}
          <div className="cooking-timer-bar">
            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontWeight: 700 }}>
              <Clock size={16} color="var(--green)" /> {formatTimer(timerSec)}
            </span>
            <button type="button" className="btn sm" onClick={() => setTimerRunning((r) => !r)}>
              {timerRunning ? <Pause size={13} /> : <Play size={13} />}
            </button>
            <button type="button" className="btn sm ghost" onClick={() => { setTimerRunning(false); setTimerSec(cook * 60); }}>
              <RotateCcw size={13} />
            </button>
          </div>

          <ol className="steps">
            {instructionsList.map((s, idx) => (
              <li
                key={idx}
                onClick={() => setActiveStep(idx)}
                style={{
                  lineHeight: 1.7,
                  marginBottom: "0.7rem",
                  padding: "8px 10px",
                  borderRadius: "10px",
                  cursor: "pointer",
                  background: idx === activeStep ? "var(--blue)" : "transparent",
                  fontWeight: idx === activeStep ? 700 : 400,
                }}
              >
                {s}
              </li>
            ))}
          </ol>

          <div style={{ display: "flex", gap: "8px", marginTop: "10px" }}>
            <button type="button" className="btn sm ghost" disabled={activeStep === 0} onClick={() => setActiveStep((s) => Math.max(0, s - 1))}>
              <ChevronLeft size={14} /> {lang === "ar" ? "السابق" : "Prev"}
            </button>
            <button type="button" className="btn sm" disabled={activeStep >= instructionsList.length - 1} onClick={() => setActiveStep((s) => Math.min(instructionsList.length - 1, s + 1))}>
              {lang === "ar" ? "الخطوة التالية" : "Next Step"} <ChevronRight size={14} />
            </button>
          </div>
        </div>
      </div>

      {/* Action Buttons */}
      <div style={{ marginTop: "2rem", display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "center" }}>
        <button
          className="btn"
          onClick={add}
          style={{ display: "inline-flex", alignItems: "center", gap: "8px", padding: "0.9rem 1.8rem" }}
        >
          <ShoppingCart size={18} />
          {added
            ? lang === "ar"
              ? "تحديث المقادير في منظم الوجبات"
              : "Update in Meal Organizer"
            : lang === "ar"
            ? "أضف لمنظم الوجبات الأسبوعي"
            : "Add to Meal Organizer"}
        </button>

        {added && (
          <Link
            to="/remix"
            className="btn ghost"
            style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
          >
            {lang === "ar" ? "عدّل المكونات واقترح أكلات بديلة →" : "Remix Ingredients & Alternatives →"}
          </Link>
        )}
      </div>

      {/* Discover Similar Flavors */}
      {similarFlavors.length > 0 && (
        <div className="similar-flavors-section">
          <div className="similar-flavors-head">
            <h2 style={{ display: "flex", alignItems: "center", gap: "8px", margin: 0 }}>
              <Sparkles size={21} color="var(--gold)" />
              {lang === "ar" ? "اكتشف وصفات بنكهات مشابهة" : "Discover Similar Flavors"}
            </h2>
            <span className="muted" style={{ fontSize: "0.9rem" }}>
              {lang === "ar"
                ? "وصفات من مطابخ مختلفة تتشارك نفس البصمة الذوقية"
                : "Dishes across cuisines sharing this Flavor DNA"}
            </span>
          </div>

          <div className="cards" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(245px, 1fr))" }}>
            {similarFlavors.map((item) => {
              const simR = item.recipe;
              const simId = simR.recipe_id || simR.id;
              const reason =
                item.sharedDims.length > 0
                  ? item.sharedDims.map((d) => (lang === "ar" ? d.ar : d.en)).join(" & ")
                  : lang === "ar"
                  ? "ملف نكهة متقارب"
                  : "Similar flavor profile";
              return (
                <Link
                  key={simId}
                  to={`/recipe/${simId}`}
                  className="card editorial-recipe-link similar-flavor-card"
                  style={{ padding: "12px", display: "flex", flexDirection: "column", gap: "10px" }}
                >
                  <RecipeCover recipe={simR} lang={lang} density="compact" />
                  <div className="similar-flavor-meta">
                    <span className="similar-reason-pill">{reason}</span>
                    <span className="similar-match-score">
                      {item.similarity}% {lang === "ar" ? "تطابق" : "match"}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
