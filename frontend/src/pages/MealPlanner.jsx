import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Calendar, Sparkles, RefreshCw, ShoppingCart, Clock, Users, CheckCircle2, AlertCircle, Recycle } from "lucide-react";
import { useSilla } from "../context";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";

export default function MealPlanner() {
  const { lang, pantry, addRecipe, defServ, budget } = useSilla();
  const navigate = useNavigate();

  const [days, setDays] = useState(5);
  const [servings, setServings] = useState(defServ || 4);
  const [planBudget, setPlanBudget] = useState(budget || 600);
  const [diet, setDiet] = useState("all");
  const [mealType, setMealType] = useState("main");
  const [maxTime, setMaxTime] = useState(90);
  const [planData, setPlanData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const generate = async (e) => {
    if (e) e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const pantryKeys = Object.keys(pantry || {});
      const res = await api.generateMealPlan({
        days,
        servings,
        budgetEgp: planBudget > 0 ? planBudget : null,
        diet,
        mealType,
        pantryItems: pantryKeys,
        maxTimeMin: maxTime > 0 ? maxTime : null,
      });
      setPlanData(res);
    } catch (err) {
      setError(err.message || "Could not generate meal plan.");
    } finally {
      setLoading(false);
    }
  };

  const replaceOne = async (recipeId) => {
    if (!planData?.meals) return;
    try {
      const currentIds = planData.meals.map((m) => m.recipe_id);
      const res = await api.replaceMeal({
        currentRecipeIds: currentIds,
        replaceRecipeId: recipeId,
        servings,
        diet,
        mealType,
      });
      if (res.replacement_meal) {
        const updatedMeals = planData.meals.map((m) =>
          m.recipe_id === recipeId ? { ...res.replacement_meal, day: m.day } : m
        );
        setPlanData({ ...planData, meals: updatedMeals });
      }
    } catch (err) {
      setError(err.message || "No alternative recipe matched.");
    }
  };

  const sendAllToCart = () => {
    if (!planData?.meals) return;
    planData.meals.forEach((m) => addRecipe(m.recipe_id));
    navigate("/organizer");
  };

  const shopItems = planData?.shopping_cart?.cart_items || [];

  return (
    <section className="page">
      <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "6px" }}>
        <span className="page-icon-pill">
          <Calendar size={22} color="#fff" />
        </span>
        <h1 className="h1" style={{ margin: 0 }}>
          {lang === "ar" ? "مخطط الوجبات الذكي" : "Smart Meal Planner"}
        </h1>
      </div>
      <p className="script">
        {lang === "ar"
          ? "خطط وجبات الأسبوع بذكاء مع إعادة استخدام المكونات المتشابهة وتقليل الهدر والميزانية."
          : "Plan 1 to 7 days of authentic meals while reusing shared ingredients and cutting food waste."}
      </p>

      <form onSubmit={generate} className="note" style={{ marginTop: "1rem" }}>
        <div className="row" style={{ gap: "1rem" }}>
          <label className="field-lbl">
            <span>{lang === "ar" ? "عدد الأيام" : "Days"}</span>
            <select value={days} onChange={(e) => setDays(+e.target.value)}>
              {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                <option key={d} value={d}>{d} {lang === "ar" ? "أيام" : "days"}</option>
              ))}
            </select>
          </label>
          <label className="field-lbl">
            <span>{lang === "ar" ? "الأفراد" : "Servings"}</span>
            <input type="number" min={1} max={20} value={servings} onChange={(e) => setServings(+e.target.value)} />
          </label>
          <label className="field-lbl">
            <span>{lang === "ar" ? "الميزانية (جنيه)" : "Budget (EGP)"}</span>
            <input type="number" min={0} value={planBudget} onChange={(e) => setPlanBudget(+e.target.value)} />
          </label>
          <label className="field-lbl">
            <span>{lang === "ar" ? "النظام الغذائي" : "Diet"}</span>
            <select value={diet} onChange={(e) => setDiet(e.target.value)}>
              <option value="all">{lang === "ar" ? "الكل" : "All"}</option>
              <option value="vegetarian">{lang === "ar" ? "نباتي" : "Vegetarian"}</option>
              <option value="vegan">{lang === "ar" ? "نباتي صرف" : "Vegan"}</option>
              <option value="seafood">{lang === "ar" ? "مأكولات بحرية" : "Seafood"}</option>
            </select>
          </label>
          <label className="field-lbl">
            <span>{lang === "ar" ? "نوع الوجبة" : "Meal Type"}</span>
            <select value={mealType} onChange={(e) => setMealType(e.target.value)}>
              <option value="main">{lang === "ar" ? "وجبات رئيسية (غداء/عشاء/فطار)" : "Main Meals (No Drinks/Desserts)"}</option>
              <option value="lunch">{lang === "ar" ? "غداء" : "Lunch"}</option>
              <option value="dinner">{lang === "ar" ? "عشاء" : "Dinner"}</option>
              <option value="breakfast">{lang === "ar" ? "فطار" : "Breakfast"}</option>
              <option value="snacks">{lang === "ar" ? "سناكس ومقبلات" : "Snacks"}</option>
              <option value="desserts">{lang === "ar" ? "حلويات" : "Desserts"}</option>
              <option value="drinks">{lang === "ar" ? "مشروبات" : "Drinks"}</option>
            </select>
          </label>
          <label className="field-lbl">
            <span>{lang === "ar" ? "أقصى وقت (د)" : "Max Time (m)"}</span>
            <input type="number" min={15} max={240} value={maxTime} onChange={(e) => setMaxTime(+e.target.value)} />
          </label>
        </div>
        <button className="btn" type="submit" disabled={loading} style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
          <Sparkles size={17} />
          {loading
            ? (lang === "ar" ? "جاري التخطيط الذكي..." : "Optimizing Plan...")
            : (lang === "ar" ? "أنشئ خطة الوجبات" : "Generate Smart Meal Plan")}
        </button>
      </form>

      {error && (
        <p className="warn" style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "1rem" }}>
          <AlertCircle size={16} /> {error}
        </p>
      )}

      {planData && planData.success && (
        <div style={{ marginTop: "1.5rem" }}>
          <div className="note" style={{ marginBottom: "1.2rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
              <div>
                <h2 style={{ margin: 0 }}>
                  {lang === "ar" ? `خطة ${planData.days} أيام متكاملة` : `${planData.days}-Day Optimized Meal Plan`}
                </h2>
                <p className="muted" style={{ margin: "4px 0" }}>
                  {lang === "ar"
                    ? `التكلفة التقديرية للنواقص: ${planData.total_estimated_cost_egp} جنيه (${planData.cost_per_meal_egp} جنيه/وجبة)`
                    : `Estimated grocery cost: ${planData.total_estimated_cost_egp} EGP (~${planData.cost_per_meal_egp} EGP/meal)`}
                </p>
              </div>
              <button className="btn" onClick={sendAllToCart} style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
                <ShoppingCart size={18} />
                {lang === "ar" ? "نقل الخطة لمخطط المطبخ" : "Send Plan to Kitchen Hub"}
              </button>
            </div>

            <ul style={{ margin: "0.75rem 0 0", paddingInlineStart: "1.2rem" }}>
              {planData.explanations?.map((ex, i) => (
                <li key={i} className="ok" style={{ fontWeight: 600, fontSize: "0.92rem" }}>
                  <CheckCircle2 size={14} style={{ verticalAlign: "middle", marginInlineEnd: "6px" }} />
                  {ex}
                </li>
              ))}
            </ul>

            {planData.reused_ingredients?.length > 0 && (
              <div style={{ marginTop: "10px" }}>
                <b style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.9rem" }}>
                  <Recycle size={15} color="var(--green)" />
                  {lang === "ar" ? "مكونات مشتركة أعيد استخدامها لتقليل الهدر:" : "Shared ingredients reused across days:"}
                </b>
                <div className="chips" style={{ marginTop: "6px" }}>
                  {planData.reused_ingredients.map((ing, i) => (
                    <span key={i} className="chip on" style={{ fontSize: "0.8rem", padding: "2px 10px" }}>{ing}</span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="cards">
            {planData.meals.map((m) => (
              <div key={m.recipe_id} className="card" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span className="badge">{lang === "ar" ? `اليوم ${m.day}` : `Day ${m.day}`}</span>
                  {m.reuse_overlap_count > 0 && (
                    <span className="muted" style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--green)" }}>
                      +{m.reuse_overlap_count} {lang === "ar" ? "مشترك" : "reused"}
                    </span>
                  )}
                </div>
                <Link to={`/recipe/${m.recipe_id}`} style={{ textDecoration: "none", display: "block" }}>
                  <RecipeCover
                    recipe={{
                      ...m,
                      id: m.recipe_id,
                      prep: m.prep_time_min,
                      cook: m.cook_time_min,
                    }}
                    lang={lang}
                    density="compact"
                  />
                </Link>
                <button
                  type="button"
                  className="btn sm ghost"
                  onClick={() => replaceOne(m.recipe_id)}
                  style={{ marginTop: "auto", display: "inline-flex", alignItems: "center", gap: "5px", justifyContent: "center" }}
                >
                  <RefreshCw size={13} />
                  {lang === "ar" ? "تبديل الوجبة" : "Swap Meal"}
                </button>
              </div>
            ))}
          </div>

          {shopItems.length > 0 && (
            <div className="note" style={{ marginTop: "1.5rem" }}>
              <h3>{lang === "ar" ? `قائمة المشتريات الموحدة (${shopItems.length} صنف)` : `Consolidated Shopping List (${shopItems.length} items)`}</h3>
              <ul className="list">
                {shopItems.slice(0, 12).map((item, idx) => (
                  <li key={idx}>
                    <span>{lang === "ar" ? (item.canonical_name_ar || item.product_name) : item.product_name} ({item.packages_to_buy}×{item.package_size}{item.package_unit})</span>
                    <b>{Math.round(item.total_item_cost_egp || 0)} EGP</b>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
