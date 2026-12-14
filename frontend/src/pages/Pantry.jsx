import { useState, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { Archive, Check, Plus, Search, AlertTriangle, Calendar, Sparkles, Clock, ChefHat } from "lucide-react";
import { useSilla } from "../context";
import { P } from "../data";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";

const EGYPTIAN_STAPLES = ["ING0051", "ING0126", "ING0139", "ING0058", "ING0133", "ING0104"];

export default function Pantry() {
  const { pantry, togglePantry, setPantryQty, lang } = useSilla();
  const [dbIngredients, setDbIngredients] = useState([]);
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("All");
  const [suggestions, setSuggestions] = useState([]);
  const [loadingSug, setLoadingSug] = useState(false);
  const [expiryDates, setExpiryDates] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("silla_pantry_expiry") || "{}");
    } catch {
      return {};
    }
  });

  useEffect(() => {
    async function loadIngredients() {
      try {
        const data = await api.getIngredients();
        if (Array.isArray(data) && data.length) {
          setDbIngredients(data);
        }
      } catch (e) {
        console.warn("Using fallback local pantry items:", e);
      }
    }
    loadIngredients();
  }, []);

  const updateExpiry = (id, dateStr) => {
    const next = { ...expiryDates };
    if (!dateStr) delete next[id];
    else next[id] = dateStr;
    setExpiryDates(next);
    try {
      localStorage.setItem("silla_pantry_expiry", JSON.stringify(next));
    } catch {
      // ignore storage quota errors
    }
  };

  const catalogItems = useMemo(() => {
    if (dbIngredients.length > 0) {
      return dbIngredients.map((i) => ({
        id: i.ingredient_id,
        ar: i.canonical_name_ar,
        en: i.canonical_name_en,
        unit: i.default_unit || "g",
        category: i.category || "Other",
      }));
    }
    return Object.entries(P).map(([k, v]) => ({
      id: k,
      ar: v.ar,
      en: v.en,
      unit: v.unit || "g",
      category: "Staples",
    }));
  }, [dbIngredients]);

  const categories = useMemo(() => {
    const s = new Set(["All"]);
    catalogItems.forEach((i) => s.add(i.category));
    return Array.from(s);
  }, [catalogItems]);

  const hasInPantry = (k) => Boolean(pantry && pantry[k]);
  const today = new Date();

  const expiringSoon = useMemo(() => {
    return catalogItems.filter((item) => {
      if (!hasInPantry(item.id) || !expiryDates[item.id]) return false;
      const diffDays = (new Date(expiryDates[item.id]) - today) / (1000 * 3600 * 24);
      return diffDays <= 4;
    });
  }, [catalogItems, pantry, expiryDates]);

  // Fetch smart "What Can I Cook Right Now?" suggestions from backend
  useEffect(() => {
    const pantryKeys = Object.keys(pantry || {});
    if (pantryKeys.length === 0) {
      setSuggestions([]);
      return;
    }
    let active = true;
    async function loadSuggestions() {
      setLoadingSug(true);
      try {
        const res = await api.getPantrySuggestions({
          pantryItems: pantryKeys,
          expiringItems: expiringSoon.map((e) => e.id),
          topK: 6,
        });
        if (active) setSuggestions(res.suggestions || []);
      } catch (e) {
        console.warn("Pantry suggestions notice:", e);
      } finally {
        if (active) setLoadingSug(false);
      }
    }
    loadSuggestions();
    return () => {
      active = false;
    };
  }, [pantry, expiringSoon]);

  const addStaples = () => {
    EGYPTIAN_STAPLES.forEach((id) => {
      if (!hasInPantry(id)) setPantryQty(id, 500);
    });
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return catalogItems.filter((i) => {
      const catOk = catFilter === "All" || i.category === catFilter;
      const qOk = !q || `${i.ar} ${i.en} ${i.category}`.toLowerCase().includes(q);
      return catOk && qOk;
    });
  }, [catalogItems, search, catFilter]);

  const have = catalogItems.filter((i) => hasInPantry(i.id));
  const rest = filtered.filter((i) => !hasInPantry(i.id));

  return (
    <section className="page">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "10px", marginBottom: "4px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          <span className="page-icon-pill">
            <Archive size={22} color="#fff" />
          </span>
          <h1 className="h1" style={{ margin: 0 }}>
            {lang === "ar" ? "مخزون المطبخ الذكي" : "Smart Kitchen Pantry"}
          </h1>
        </div>
        <button type="button" className="btn sm" onClick={addStaples} style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
          <Sparkles size={14} />
          {lang === "ar" ? "أضف أساسيات المطبخ المصري" : "Add Egyptian Staples"}
        </button>
      </div>

      <p className="script">
        {lang === "ar"
          ? "سجل المكونات الموجودة في مطبخك لنرشح لك أكلات جاهزة للطبخ فوراً ونخصمها من السلة."
          : "Track your kitchen inventory to unlock instant recipe matches and cut food waste."}
      </p>

      {expiringSoon.length > 0 && (
        <div className="note" style={{ marginBottom: "1rem", borderColor: "#b33", background: "#fff5f5" }}>
          <b className="warn" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
            <AlertTriangle size={16} />
            {lang === "ar"
              ? `${expiringSoon.length} مكونات تقترب من انتهاء الصلاحية!`
              : `${expiringSoon.length} pantry item(s) expiring soon or expired!`}
          </b>
          <div className="chips">
            {expiringSoon.map((i) => (
              <span key={i.id} className="chip miss">
                {lang === "ar" ? i.ar : i.en} ({expiryDates[i.id]})
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Smart Pantry-to-Recipe Suggestions */}
      {suggestions.length > 0 && (
        <div style={{ margin: "1.2rem 0 2rem" }}>
          <h2 style={{ display: "flex", alignItems: "center", gap: "8px", marginBottom: "0.8rem" }}>
            <ChefHat size={22} color="var(--green)" />
            {lang === "ar" ? "أكلات يمكنك طبخها الآن من مطبخك" : "What You Can Cook Right Now"}
          </h2>
          {loadingSug ? (
            <p className="muted">{lang === "ar" ? "جاري فحص 320 وصفة..." : "Scanning 320 recipes..."}</p>
          ) : (
            <div className="cards">
              {suggestions.map((s) => (
                <Link key={s.recipe_id} to={`/recipe/${s.recipe_id}`} className="card" style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
                  <RecipeCover
                    recipe={{
                      ...s,
                      id: s.recipe_id,
                      prep: s.total_time_min ? Math.round(s.total_time_min * 0.4) : 15,
                      cook: s.total_time_min ? Math.round(s.total_time_min * 0.6) : 25,
                    }}
                    lang={lang}
                    density="compact"
                  />
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="badge" style={{ background: "var(--sage)", color: "var(--green)" }}>
                      {s.coverage_pct}% {lang === "ar" ? "جاهز" : "ready"} ({s.matched_count}/{s.total_ingredients})
                    </span>
                    <span className="muted" style={{ fontSize: "0.8rem" }}>
                      <Clock size={12} style={{ verticalAlign: "middle" }} /> {s.total_time_min}m
                    </span>
                  </div>
                  {s.missing_ingredients?.length > 0 && (
                    <p className="muted" style={{ fontSize: "0.8rem", margin: 0 }}>
                      {lang === "ar" ? "ينقصها: " : "Missing: "}
                      {s.missing_ingredients.slice(0, 3).join("، ")}
                    </p>
                  )}
                </Link>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Active Pantry Inventory */}
      <div className="note" style={{ marginBottom: "1.5rem" }}>
        <h2>{lang === "ar" ? `متوفر في مطبخي (${have.length})` : `In My Kitchen (${have.length})`}</h2>
        {have.length === 0 ? (
          <p className="muted">{lang === "ar" ? "اضغط على أي مكون أدناه لإضافته إلى مخزونك." : "Tap any ingredient below to add it to your kitchen."}</p>
        ) : (
          <div style={{ display: "grid", gap: "0.7rem" }}>
            {have.map((item) => (
              <div key={item.id} className="pantry-row">
                <button className="chip on" onClick={() => togglePantry(item.id)} style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
                  <Check size={14} /> {lang === "ar" ? item.ar : item.en}
                </button>
                <div className="pantry-inputs">
                  <input
                    type="number"
                    min={1}
                    aria-label="Quantity"
                    value={pantry[item.id] || 100}
                    onChange={(e) => setPantryQty(item.id, e.target.value)}
                    style={{ width: "84px", padding: "4px 8px", borderRadius: "8px", border: "1.5px solid var(--green)" }}
                  />
                  <span className="muted">{item.unit}</span>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: "4px", fontSize: "0.82rem" }}>
                    <Calendar size={13} />
                    <input
                      type="date"
                      aria-label="Optional expiration date"
                      value={expiryDates[item.id] || ""}
                      onChange={(e) => updateExpiry(item.id, e.target.value)}
                      style={{ padding: "3px 6px", borderRadius: "8px", border: "1px solid rgba(36,74,58,.3)" }}
                    />
                  </label>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Search & Category Filter for all 140 Ingredients */}
      <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "center", marginBottom: "0.8rem" }}>
        <div style={{ position: "relative", flex: "1 1 280px", maxWidth: "460px" }}>
          <input
            className="search"
            type="search"
            placeholder={lang === "ar" ? `ابحث في ${catalogItems.length} مكوناً...` : `Search ${catalogItems.length} ingredients...`}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ paddingInlineStart: "2.8rem", width: "100%", maxWidth: "100%", margin: 0 }}
          />
          <Search size={18} color="var(--green)" style={{ position: "absolute", top: "50%", transform: "translateY(-50%)", insetInlineStart: "1rem" }} />
        </div>
      </div>

      <div className="chips" style={{ marginBottom: "1rem" }}>
        {categories.map((c) => (
          <button key={c} className={"chip" + (catFilter === c ? " on" : "")} onClick={() => setCatFilter(c)} style={{ fontSize: "0.84rem" }}>
            {c}
          </button>
        ))}
      </div>

      <h3>{lang === "ar" ? `أضف مكونات إلى مخزونك (${rest.length})` : `Add Ingredients to Your Pantry (${rest.length})`}</h3>
      <div className="chips">
        {rest.map((item) => (
          <button
            key={item.id}
            className="chip"
            onClick={() => togglePantry(item.id)}
            style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
          >
            <Plus size={14} /> {lang === "ar" ? item.ar : item.en}
          </button>
        ))}
      </div>
    </section>
  );
}
