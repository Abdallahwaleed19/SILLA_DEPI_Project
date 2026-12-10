import { useState, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import {
  Calendar,
  ChefHat,
  CheckCircle2,
  Clock,
  RefreshCw,
  ArrowUp,
  ArrowDown,
  Sparkles,
  AlertTriangle,
  Archive,
  Copy,
  Check,
  Utensils,
} from "lucide-react";
import { useSilla } from "../context";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";

export default function MealOrganizer() {
  const {
    pantry,
    setPantryQty,
    pantryMeta,
    liveIngredients,
    defServ,
    setDefServ,
    lang,
  } = useSilla();

  const [days, setDays] = useState(7);
  const [householdSize, setHouseholdSize] = useState(defServ || 4);
  const [diet, setDiet] = useState("all");
  const [allowMultiDay, setAllowMultiDay] = useState(true);
  const [seedOffset, setSeedOffset] = useState(0);

  const [activeTab, setActiveTab] = useState("schedule");
  const [scheduleData, setScheduleData] = useState(null);
  const [discoverData, setDiscoverData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState("");
  const [copied, setCopied] = useState(false);

  // Build structured pantry_items payload from actual Pantry context
  const pantryPayload = useMemo(() => {
    const ingLookup = {};
    (liveIngredients || []).forEach((i) => {
      ingLookup[i.ingredient_id] = i;
    });
    return Object.entries(pantry || {})
      .filter(([, qty]) => Number(qty) > 0)
      .map(([id, qty]) => {
        const meta = pantryMeta?.[id] || {};
        const ing = ingLookup[id] || {};
        return {
          id,
          ingredient_id: id,
          name: ing.canonical_name_en || ing.canonical_name_ar || id,
          quantity: Number(qty),
          unit: meta.unit || ing.default_unit || "unit",
          expires_at: meta.expires_at || null,
        };
      });
  }, [pantry, pantryMeta, liveIngredients]);

  const loadOrganizer = async (offsetOverride = seedOffset) => {
    setLoading(true);
    try {
      const [schedRes, discRes] = await Promise.all([
        api.generateWeeklySchedule({
          pantryItems: pantryPayload,
          days,
          householdSize,
          diet,
          allowMultiDay,
          seedOffset: offsetOverride,
        }),
        api.discoverFromPantry({
          pantryItems: pantryPayload,
          householdSize,
          diet,
          topK: 12,
        }),
      ]);
      setScheduleData(schedRes);
      setDiscoverData(discRes);
    } catch (e) {
      console.warn("Meal organizer notice:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOrganizer(seedOffset);
  }, [days, householdSize, diet, allowMultiDay, pantryPayload.length]);

  const regenerateSchedule = () => {
    const nextOffset = (seedOffset + 2) % 24;
    setSeedOffset(nextOffset);
    loadOrganizer(nextOffset);
  };

  const markPrepared = async (slot) => {
    try {
      const res = await api.consumeMealFromPantry({
        recipeId: slot.recipe_id,
        portionsCooked: slot.portions_prepared,
        pantryItems: pantryPayload,
      });
      // Deduct updated quantities in actual Pantry context
      (res.updated_pantry || []).forEach((up) => {
        const key = up.id || up.ingredient_id;
        if (key) setPantryQty(key, up.quantity);
      });
      setScheduleData((prev) => {
        if (!prev?.schedule) return prev;
        return {
          ...prev,
          schedule: prev.schedule.map((s) =>
            s.slot_id === slot.slot_id
              ? {
                  ...s,
                  prepared: true,
                  remaining_portions: Math.max(0, s.portions_prepared - s.portions_per_day),
                }
              : s
          ),
        };
      });
      setNotice(
        lang === "ar"
          ? `تم تسجيل تحضير "${slot.recipe_name_ar}" وخصم ${res.deducted_count} مكون من مطبخك.`
          : `Marked "${slot.recipe_name_en}" as prepared and deducted ${res.deducted_count} ingredient(s) from Pantry.`
      );
      setTimeout(() => setNotice(""), 4000);
    } catch (e) {
      console.warn(e);
    }
  };

  const moveSlot = (idx, dir) => {
    setScheduleData((prev) => {
      if (!prev?.schedule) return prev;
      const arr = [...prev.schedule];
      const target = idx + dir;
      if (target < 0 || target >= arr.length) return prev;
      [arr[idx], arr[target]] = [arr[target], arr[idx]];
      return { ...prev, schedule: arr };
    });
  };

  const replaceSlot = async (slot) => {
    try {
      const usedIds = (scheduleData?.schedule || []).map((s) => s.recipe_id);
      const res = await api.generateWeeklySchedule({
        pantryItems: pantryPayload,
        days: slot.span_days || 1,
        householdSize,
        diet,
        allowMultiDay: slot.span_days > 1,
        excludeRecipeIds: usedIds,
      });
      const replacement = res?.schedule?.[0];
      if (!replacement) return;
      setScheduleData((prev) => ({
        ...prev,
        schedule: prev.schedule.map((s) =>
          s.slot_id === slot.slot_id
            ? {
                ...replacement,
                slot_id: `slot-${slot.start_day_index}-${replacement.recipe_id}`,
                start_day_index: slot.start_day_index,
                covers_days_en: slot.covers_days_en,
                covers_days_ar: slot.covers_days_ar,
              }
            : s
        ),
      }));
    } catch (e) {
      console.warn(e);
    }
  };

  const copyMissingList = async () => {
    const missing = scheduleData?.weekly_missing_ingredients || [];
    const lines = [
      lang === "ar" ? "📋 نواقص الأسبوع من منظم وجبات SILLA:" : "📋 SILLA Weekly Missing Ingredients:",
      ...missing.map((m) => `- ${lang === "ar" ? m.name_ar : m.name_en}: ${m.quantity} ${m.unit}`),
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // ignore
    }
  };

  const schedule = scheduleData?.schedule || [];
  const discovered = discoverData?.recipes || [];
  const weeklyRequired = scheduleData?.weekly_required_ingredients || [];
  const weeklyMissing = scheduleData?.weekly_missing_ingredients || [];

  return (
    <section className="page sp-page">
      <div className="sp-header">
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <span className="page-icon-pill">
            <Calendar size={24} strokeWidth={2.2} color="#fff" />
          </span>
          <div>
            <h1 className="h1" style={{ margin: 0 }}>
              {lang === "ar" ? "منظم الوجبات الذكي — SILLA" : "SILLA Smart Meal Organizer"}
            </h1>
            <p className="muted" style={{ margin: "2px 0 0", fontSize: "0.92rem" }}>
              {lang === "ar"
                ? "نظّم جدول طبخك الأسبوعي بناءً على المكونات المتوفرة في مطبخك مع مراعاة مدة حفظ الطعام وتقليل الهدر"
                : "Turn your current Pantry inventory into a practical multi-day weekly cooking schedule"}
            </p>
          </div>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <Link to="/pantry" className="btn sm ghost">
            <Archive size={14} />
            {lang === "ar" ? `إدارة مطبخي (${pantryPayload.length})` : `Manage Pantry (${pantryPayload.length})`}
          </Link>
          <button type="button" className="btn sm" onClick={regenerateSchedule} disabled={loading}>
            <RefreshCw size={14} />
            {lang === "ar" ? "إعادة توليد الجدول" : "Regenerate Plan"}
          </button>
        </div>
      </div>

      {notice && (
        <div className="sp-banner sp-banner--ok">
          <CheckCircle2 size={16} /> {notice}
        </div>
      )}

      {/* Preferences Controls */}
      <div className="sp-controls-bar">
        <label className="field-lbl">
          {lang === "ar" ? "عدد الأيام:" : "Days:"}
          <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[3, 5, 7].map((d) => (
              <option key={d} value={d}>
                {d} {lang === "ar" ? "أيام" : "days"}
              </option>
            ))}
          </select>
        </label>

        <label className="field-lbl">
          {lang === "ar" ? "عدد الأفراد بالمنزل:" : "Household Size:"}
          <input
            type="number"
            min={1}
            max={15}
            value={householdSize}
            onChange={(e) => {
              const v = Math.max(1, Math.min(15, Number(e.target.value) || 1));
              setHouseholdSize(v);
              setDefServ(v);
            }}
          />
        </label>

        <label className="field-lbl">
          {lang === "ar" ? "النظام الغذائي:" : "Dietary Preference:"}
          <select value={diet} onChange={(e) => setDiet(e.target.value)}>
            <option value="all">{lang === "ar" ? "عادي (الكل)" : "Regular (All)"}</option>
            <option value="vegetarian">{lang === "ar" ? "نباتي" : "Vegetarian"}</option>
            <option value="vegan">{lang === "ar" ? "نباتي صرف" : "Vegan"}</option>
            <option value="seafood">{lang === "ar" ? "مأكولات بحرية" : "Seafood"}</option>
          </select>
        </label>

        <label className="sp-check-lbl">
          <input
            type="checkbox"
            checked={allowMultiDay}
            onChange={(e) => setAllowMultiDay(e.target.checked)}
          />
          <span>
            {lang === "ar" ? "توزيع الأكلة لأكثر من يوم عند أمان التخزين" : "Allow safe multi-day meal batching"}
          </span>
        </label>
      </div>

      {/* Overview KPIs */}
      <div className="sp-overview-grid">
        <div className="sp-kpi-card">
          <span className="sp-kpi-lbl">{lang === "ar" ? "مكونات مطبخك" : "Pantry Items"}</span>
          <strong className="sp-kpi-val">{pantryPayload.length}</strong>
        </div>
        <div className="sp-kpi-card">
          <span className="sp-kpi-lbl">{lang === "ar" ? "الأيام المغطاة" : "Days Covered"}</span>
          <strong className="sp-kpi-val">{scheduleData?.days_covered || 0} / {days}</strong>
        </div>
        <div className="sp-kpi-card">
          <span className="sp-kpi-lbl">{lang === "ar" ? "توافق المخزون" : "Pantry Suitability"}</span>
          <strong className="sp-kpi-val">{scheduleData?.average_suitability_pct || 0}%</strong>
        </div>
        <div className="sp-kpi-card">
          <span className="sp-kpi-lbl">{lang === "ar" ? "نواقص الأسبوع" : "Weekly Missing"}</span>
          <strong className="sp-kpi-val">{weeklyMissing.length}</strong>
        </div>
      </div>

      {pantryPayload.length === 0 && (
        <div className="sp-banner sp-banner--warn">
          <AlertTriangle size={18} />
          <span>
            {lang === "ar"
              ? "مطبخك فارغ حالياً! أضف المكونات المتوفرة لديك في صفحة مطبخي ليرشح لك المنظم أكلات بمكوناتك."
              : "Your Pantry is empty! Add ingredients in My Pantry so SILLA can organize your week around what you have."}
          </span>
        </div>
      )}

      {/* Tabs */}
      <div className="chips" style={{ margin: "1.1rem 0" }}>
        {[
          { id: "schedule", en: `Weekly Schedule (${schedule.length} dishes)`, ar: `الجدول الأسبوعي (${schedule.length} أكلات)` },
          { id: "discover", en: `Cook Now Discovery (${discovered.length})`, ar: `أكلات بمكوناتك الآن (${discovered.length})` },
          { id: "ingredients", en: `Weekly Ingredients & Missing (${weeklyMissing.length})`, ar: `مقادير الأسبوع والنواقص (${weeklyMissing.length})` },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            className={`chip ${activeTab === t.id ? "on" : ""}`}
            onClick={() => setActiveTab(t.id)}
          >
            {lang === "ar" ? t.ar : t.en}
          </button>
        ))}
      </div>

      {loading && <p className="muted">{lang === "ar" ? "جاري تنظيم جدول الأسبوع من مطبخك..." : "Organizing weekly meals from your Pantry..."}</p>}

      {/* TAB 1: WEEKLY SCHEDULE WITH MULTI-DAY DURATION */}
      {activeTab === "schedule" && (
        <div className="sp-store-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(310px, 1fr))" }}>
          {schedule.map((slot, idx) => (
            <div key={slot.slot_id} className="card" style={{ display: "flex", flexDirection: "column", gap: "10px", opacity: slot.prepared ? 0.8 : 1 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                <span className="badge" style={{ background: slot.span_days > 1 ? "var(--gold)" : "var(--sage)", color: "var(--green)" }}>
                  {lang === "ar" ? slot.covers_days_ar : slot.covers_days_en}
                  {slot.span_days > 1 ? ` (${slot.span_days} ${lang === "ar" ? "أيام" : "days"})` : ""}
                </span>
                <span className="sp-badge sp-badge--verified">
                  {slot.suitability_pct}% {lang === "ar" ? "مناسب" : "match"}
                </span>
              </div>

              <Link to={`/recipe/${slot.recipe_id}`} style={{ textDecoration: "none", display: "block" }}>
                <RecipeCover
                  recipe={{
                    id: slot.recipe_id,
                    recipe_name_en: slot.recipe_name_en,
                    recipe_name_ar: slot.recipe_name_ar,
                    category: slot.category,
                    cuisine: slot.cuisine,
                    prep_time_min: slot.prep_time_min,
                    cook_time_min: slot.cook_time_min,
                    servings: slot.portions_prepared,
                  }}
                  lang={lang}
                  density="compact"
                />
              </Link>

              <div className="muted" style={{ fontSize: "0.82rem", display: "grid", gap: "4px" }}>
                <span>
                  <Utensils size={12} style={{ verticalAlign: "middle", marginInlineEnd: "4px" }} />
                  {lang === "ar"
                    ? `يُطبخ لـ ${slot.portions_prepared} حصة (${slot.portions_per_day}/يوم) · المتبقي: ${slot.remaining_portions}`
                    : `Prepared: ${slot.portions_prepared} portions (${slot.portions_per_day}/day) · Remaining: ${slot.remaining_portions}`}
                </span>
                <span style={{ color: "#4b5563" }}>
                  <Clock size={12} style={{ verticalAlign: "middle", marginInlineEnd: "4px" }} />
                  {lang === "ar" ? slot.storage_note_ar : slot.storage_note_en}
                </span>
                {slot.missing_ingredients?.length > 0 && (
                  <span style={{ color: "#9a3412" }}>
                    {lang === "ar" ? "ينقصها: " : "Missing: "}
                    {slot.missing_ingredients.slice(0, 3).map((m) => (lang === "ar" ? m.name_ar : m.name_en)).join("، ")}
                  </span>
                )}
              </div>

              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "auto" }}>
                <button
                  type="button"
                  className="btn sm"
                  disabled={slot.prepared}
                  onClick={() => markPrepared(slot)}
                >
                  <CheckCircle2 size={13} />
                  {slot.prepared
                    ? lang === "ar" ? "تم التحضير" : "Prepared"
                    : lang === "ar" ? "تم الطبخ (خصم من المطبخ)" : "Mark Prepared"}
                </button>
                <button type="button" className="btn sm ghost" onClick={() => replaceSlot(slot)} title="Replace meal">
                  <RefreshCw size={13} />
                </button>
                <button type="button" className="btn sm ghost" disabled={idx === 0} onClick={() => moveSlot(idx, -1)} title="Move earlier">
                  <ArrowUp size={13} />
                </button>
                <button type="button" className="btn sm ghost" disabled={idx === schedule.length - 1} onClick={() => moveSlot(idx, 1)} title="Move later">
                  <ArrowDown size={13} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 2: PANTRY-BASED RECIPE DISCOVERY */}
      {activeTab === "discover" && (
        <div className="sp-store-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(290px, 1fr))" }}>
          {discovered.map((rec) => (
            <div key={rec.recipe_id} className="card" style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span className={`sp-badge ${rec.fully_ready ? "sp-badge--verified" : "sp-badge--recent"}`}>
                  {rec.fully_ready
                    ? lang === "ar" ? "جاهزة 100% من مطبخك" : "100% Pantry Ready"
                    : `${rec.suitability_pct}% ${lang === "ar" ? "متوفر" : "available"}`}
                </span>
                {rec.expiring_used_count > 0 && (
                  <span className="sp-badge sp-badge--estimated">
                    <Sparkles size={11} /> {rec.expiring_used_count} {lang === "ar" ? "قريب الانتهاء" : "expiring"}
                  </span>
                )}
              </div>

              <Link to={`/recipe/${rec.recipe_id}`} style={{ textDecoration: "none" }}>
                <RecipeCover
                  recipe={{
                    id: rec.recipe_id,
                    recipe_name_en: rec.recipe_name_en,
                    recipe_name_ar: rec.recipe_name_ar,
                    category: rec.category,
                    cuisine: rec.cuisine,
                    prep_time_min: rec.prep_time_min,
                    cook_time_min: rec.cook_time_min,
                    servings: rec.servings,
                  }}
                  lang={lang}
                  density="compact"
                />
              </Link>

              <div className="muted" style={{ fontSize: "0.8rem" }}>
                <div>
                  <b>{lang === "ar" ? "متوفر:" : "Available:"}</b>{" "}
                  {rec.available_ingredients.slice(0, 4).map((a) => (lang === "ar" ? a.name_ar : a.name_en)).join("، ") || "—"}
                </div>
                {rec.missing_ingredients.length > 0 && (
                  <div style={{ color: "#9a3412", marginTop: "3px" }}>
                    <b>{lang === "ar" ? "ناقص:" : "Missing:"}</b>{" "}
                    {rec.missing_ingredients.slice(0, 4).map((m) => `${lang === "ar" ? m.name_ar : m.name_en} (${m.quantity}${m.unit})`).join("، ")}
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* TAB 3: WEEKLY INGREDIENTS & SMALLEST MISSING LIST */}
      {activeTab === "ingredients" && (
        <div className="sp-two-col">
          <div className="note">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" }}>
              <h3 style={{ margin: 0 }}>
                {lang === "ar" ? `نواقص الأسبوع (${weeklyMissing.length})` : `Smallest Missing List (${weeklyMissing.length})`}
              </h3>
              <button type="button" className="btn sm" onClick={copyMissingList}>
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? (lang === "ar" ? "تم النسخ" : "Copied") : (lang === "ar" ? "نسخ النواقص" : "Copy Missing")}
              </button>
            </div>
            {weeklyMissing.length === 0 ? (
              <p className="muted">
                {lang === "ar" ? "كل مقادير جدول الأسبوع متوفرة في مطبخك!" : "All weekly ingredients are covered by your Pantry!"}
              </p>
            ) : (
              <ul className="list">
                {weeklyMissing.map((m, i) => (
                  <li key={i}>
                    <span>{lang === "ar" ? m.name_ar : m.name_en}</span>
                    <b>{m.quantity} {m.unit}</b>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>
              {lang === "ar" ? `إجمالي مقادير الأسبوع (${weeklyRequired.length})` : `Total Weekly Ingredients Required (${weeklyRequired.length})`}
            </h3>
            <ul className="list">
              {weeklyRequired.slice(0, 20).map((r, i) => (
                <li key={i}>
                  <span>{lang === "ar" ? r.name_ar : r.name_en}</span>
                  <b>{r.quantity} {r.unit}</b>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
