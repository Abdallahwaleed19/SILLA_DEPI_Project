import { useState, useMemo, useEffect } from "react";
import { Link } from "react-router-dom";
import { Search, Clock, Users, Flame, BookOpen, Sparkles, ArrowUpRight, X } from "lucide-react";
import { useSilla } from "../context";
import { RECIPES } from "../data";
import { getRecipeImageEntry } from "../recipeImages";
import RecipeImage from "../components/RecipeImage";
import api from "../services/api";

const CATEGORIES = [
  { id: "All", en: "All Dishes", ar: "جميع الأكلات" },
  { id: "Main Course", en: "Main Dishes", ar: "أطباق رئيسية" },
  { id: "Dessert", en: "Desserts & Sweets", ar: "حلويات شرقية وغربية" },
  { id: "Seafood", en: "Seafood", ar: "مأكولات بحرية وأسماك" },
  { id: "Breakfast", en: "Breakfast & Foul", ar: "فطار وشعبيات" },
  { id: "Soup", en: "Soups", ar: "شوربات وطواجن" },
  { id: "Salad", en: "Salads & Mezze", ar: "سلطات ومقبلات" },
  { id: "Beverage", en: "Drinks", ar: "مشروبات وعصائر" },
  { id: "Appetizer", en: "Appetizers", ar: "مقبلات خفيفة" },
];

const SYNONYM_GROUPS = [
  ["فراخ", "دجاج", "chicken"],
  ["لحمه", "لحم", "لحوم", "meat", "beef"],
  ["رز", "ارز", "rice"],
  ["بطاطس", "potato", "potatoes"],
  ["طعميه", "فلافل", "falafel", "taameya"],
  ["لبن", "حليب", "milk"],
  ["جبنه", "جبن", "cheese"],
  ["مكرونه", "باستا", "pasta", "macaroni"],
  ["بشاميل", "bechamel"],
  ["كشري", "koshari"],
  ["ملوخيه", "molokhia"],
  ["حواوشي", "hawawshi"],
  ["عدس", "lentils", "lentil"],
  ["سمك", "fish"],
  ["جمبري", "shrimp"],
  ["بيض", "egg", "eggs"],
  ["شوربه", "soup"],
  ["سلطه", "salad"],
  ["بيتزا", "pizza"],
  ["برجر", "burger"],
];

const SEARCH_STOP_WORDS = new Set([
  "عايز", "عاوز", "اعمل", "اطبخ", "وصفه", "وصفات", "اكله", "اكلات", "طريقه", "عمل",
  "نفسي", "في", "من", "مع", "على", "عن", "ممكن", "هاتلي", "اقترح", "لـ", "ال",
  "want", "make", "cook", "recipe", "recipes", "dish", "meal", "how", "to", "for", "with", "the", "a", "an",
]);

function normalizeSearchText(str) {
  return (str || "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function stripProclitic(tok) {
  if (tok.startsWith("بال") && tok.length >= 5) return tok.slice(3);
  if (tok.startsWith("وال") && tok.length >= 5) return tok.slice(3);
  if (tok.startsWith("ال") && tok.length >= 4) return tok.slice(2);
  if ((tok.startsWith("ب") || tok.startsWith("و") || tok.startsWith("ل")) && tok.length >= 5) {
    return tok.slice(1);
  }
  return tok;
}

function expandTokenVariants(tok) {
  const base = stripProclitic(tok);
  const variants = new Set([tok, base]);
  for (const grp of SYNONYM_GROUPS) {
    if (grp.includes(tok) || grp.includes(base)) {
      grp.forEach((g) => variants.add(g));
    }
  }
  return [...variants];
}

export default function Recipes() {
  const { liveRecipes, lang } = useSilla();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("All");
  const [nlpMatches, setNlpMatches] = useState(null);
  const [nlpLoading, setNlpLoading] = useState(false);

  const catalog = useMemo(() => {
    return liveRecipes.length > 0 ? liveRecipes : RECIPES;
  }, [liveRecipes]);

  // Debounced smart NLP semantic search via /api/search
  useEffect(() => {
    const trimmed = q.trim();
    if (trimmed.length < 2) {
      setNlpMatches(null);
      setNlpLoading(false);
      return;
    }

    let cancelled = false;
    setNlpLoading(true);
    const timer = setTimeout(async () => {
      try {
        const res = await api.search(trimmed, 12);
        if (cancelled) return;
        if (res && res.status === "SUCCESS" && Array.isArray(res.matched_recipes)) {
          const scoreMap = {};
          res.matched_recipes.forEach((m, idx) => {
            scoreMap[m.recipe_id] = {
              score: m.similarity_score || 0.5,
              rankBonus: Math.max(0, 12 - idx) * 5,
            };
          });
          setNlpMatches(scoreMap);
        } else {
          setNlpMatches({});
        }
      } catch {
        if (!cancelled) setNlpMatches(null);
      } finally {
        if (!cancelled) setNlpLoading(false);
      }
    }, 260);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [q]);

  const { list, allCatMatchesCount } = useMemo(() => {
    const trimmed = q.trim();
    const normQ = normalizeSearchText(trimmed);
    const rawTokens = normQ ? normQ.split(" ").filter((t) => t.length > 1) : [];
    const tokens = rawTokens.filter((t) => !SEARCH_STOP_WORDS.has(t));
    const activeTokens = tokens.length > 0 ? tokens : rawTokens;

    const strictMatches = [];
    const fallbackMatches = [];

    for (const r of catalog) {
      const rEn = r.en || r.recipe_name_en || "";
      const rAr = r.ar || r.recipe_name_ar || "";
      const rCat = r.cat || r.category || "";
      const rCuisine = r.cuisine || "";
      const normTitle = normalizeSearchText(`${rAr} ${rEn}`);
      const normMeta = normalizeSearchText(`${rCat} ${rCuisine}`);
      const hay = `${normTitle} ${normMeta}`;

      if (!normQ) {
        strictMatches.push({ recipe: r, score: 1, rCat });
        continue;
      }

      let titleMatchedCount = 0;
      let hayMatchedCount = 0;
      let score = 0;

      if (normTitle.includes(normQ)) score += 120;
      if (normTitle.startsWith(normQ)) score += 40;

      for (const tok of activeTokens) {
        const variants = expandTokenVariants(tok);
        if (variants.some((v) => normTitle.includes(v))) {
          titleMatchedCount += 1;
          hayMatchedCount += 1;
          score += 30;
        } else if (variants.some((v) => hay.includes(v))) {
          hayMatchedCount += 1;
          score += 10;
        }
      }

      const numId = parseInt(String(r.id || "").replace(/\D/g, ""), 10);
      const coreBonus = numId >= 1 && numId <= 16 ? 8 : 0;

      const isStrictTitleMatch =
        normTitle.includes(normQ) ||
        (activeTokens.length > 0 && titleMatchedCount === activeTokens.length);

      if (isStrictTitleMatch) {
        strictMatches.push({ recipe: r, score: score + 50 + coreBonus, rCat });
        continue;
      }

      const hasNlp = nlpMatches && nlpMatches[r.id];
      if (hasNlp) {
        score += 60 + nlpMatches[r.id].score * 50 + nlpMatches[r.id].rankBonus;
      }

      if (hayMatchedCount > 0 || hasNlp) {
        fallbackMatches.push({ recipe: r, score: score + coreBonus, rCat });
      }
    }

    // If strict title matches exist (e.g. "ورق عنب"), show ONLY those exact dishes!
    const pool = strictMatches.length > 0 ? strictMatches : fallbackMatches;
    const totalAcrossAllCats = pool.length;
    const filtered = pool.filter(
      (item) => cat === "All" || item.rCat.toLowerCase().includes(cat.toLowerCase())
    );

    if (normQ) {
      filtered.sort((a, b) => b.score - a.score);
    }

    return {
      list: filtered.map((s) => s.recipe),
      allCatMatchesCount: totalAcrossAllCats,
    };
  }, [catalog, cat, q, nlpMatches]);

  const difficultyLabel = (diff) => {
    const d = (diff || "Medium").toLowerCase();
    if (d.includes("easy")) return lang === "ar" ? "سهلة" : "Easy";
    if (d.includes("hard")) return lang === "ar" ? "متقدمة" : "Hard";
    return lang === "ar" ? "متوسطة" : "Medium";
  };

  return (
    <section className="page">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "10px", marginBottom: "6px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <span className="page-icon-pill">
            <BookOpen size={24} strokeWidth={2.2} color="#fff" />
          </span>
          <h1 className="h1" style={{ margin: 0 }}>
            {lang === "ar" ? "موسوعة الأكلات والمقادير" : "Authentic Recipe Encyclopedia"}
          </h1>
        </div>
        <span className="count-pill">
          <Sparkles size={15} />
          {lang === "ar" ? `${list.length} أكلة موثقة` : `${list.length} dishes`}
        </span>
      </div>

      <p className="script" style={{ fontSize: "1.45rem", marginTop: "4px" }}>
        {lang === "ar"
          ? "اعرف مكونات أي أكلة مشهورة، خطوات تحضيرها، والوقت اللازم لإعدادها."
          : "Explore authentic dishes, exact ingredients, and how long each meal takes to prepare."}
      </p>

      {/* Search Bar */}
      <div style={{ position: "relative", maxWidth: "560px", margin: "1.2rem 0" }}>
        <input
          className="search"
          type="search"
          aria-label="Search recipes"
          placeholder={
            lang === "ar"
              ? "ابحث بالاسم أو المكونات: كشري، فراخ بالبطاطس، مكرونة، عدس..."
              : "Search by dish or ingredients: Koshari, chicken and potatoes, pasta..."
          }
          value={q}
          onChange={(e) => setQ(e.target.value)}
          style={{ paddingInlineStart: "2.9rem", paddingInlineEnd: "2.6rem", width: "100%", maxWidth: "100%" }}
        />
        <Search
          size={18}
          strokeWidth={2.3}
          color="var(--green)"
          style={{
            position: "absolute",
            top: "50%",
            transform: "translateY(-50%)",
            insetInlineStart: "1.05rem",
            pointerEvents: "none",
          }}
        />
        {q && (
          <button
            type="button"
            aria-label={lang === "ar" ? "مسح البحث" : "Clear search"}
            onClick={() => setQ("")}
            style={{
              position: "absolute",
              top: "50%",
              transform: "translateY(-50%)",
              insetInlineEnd: "0.75rem",
              background: "transparent",
              border: "none",
              cursor: "pointer",
              color: "var(--muted)",
              display: "inline-flex",
              alignItems: "center",
              padding: "4px",
            }}
          >
            <X size={16} />
          </button>
        )}
      </div>
      {q.trim().length >= 2 && (
        <div className="muted" style={{ fontSize: "0.85rem", marginTop: "-0.7rem", marginBottom: "1rem", display: "flex", alignItems: "center", gap: "6px" }}>
          <Sparkles size={14} color="var(--gold)" />
          {nlpLoading
            ? (lang === "ar" ? "جاري البحث الذكي في الوصفات والمكونات..." : "Searching recipes and ingredients...")
            : (lang === "ar"
                ? `تم العثور على ${list.length} وصفة مطابقة`
                : `Found ${list.length} matching recipes`)}
        </div>
      )}

      {/* Category Chips */}
      <div className="chips" style={{ marginBottom: "1.8rem" }}>
        {CATEGORIES.map((c) => {
          const isSelected = cat === c.id;
          const label = lang === "ar" ? c.ar : c.en;
          return (
            <button
              key={c.id}
              className={"chip" + (isSelected ? " on" : "")}
              aria-pressed={isSelected}
              onClick={() => setCat(c.id)}
              style={{ fontWeight: isSelected ? 700 : 600 }}
            >
              {label}
            </button>
          );
        })}
      </div>

      {/* Full-Bleed Background Dish Cards */}
      <div className="cards recipe-grid">
        {list.map((r, idx) => {
          const title = lang === "ar" ? r.ar || r.recipe_name_ar : r.en || r.recipe_name_en;
          const prep = r.prep || 15;
          const cook = r.cook || 25;
          const totalTime = prep + cook;
          const servings = r.servings || 4;
          const imageEntry = getRecipeImageEntry(r.id);
          const imgSrc = imageEntry?.image || r.photo || null;

          return (
            <Link
              key={r.id}
              to={`/recipe/${r.id}`}
              className="card recipe dish-bg-card"
              style={{ animationDelay: `${Math.min(idx, 12) * 40}ms` }}
            >
              {/* Background Dish Photo */}
              <RecipeImage
                src={imgSrc}
                alt={title}
                emoji={imageEntry?.fallbackEmoji || r.emoji}
                recipeId={r.id}
                reason={imageEntry?.reason}
                className="dish-bg-img"
                fallbackClassName="dish-bg-fallback"
              />
              <div className="dish-bg-overlay" />

              {/* Top Badges */}
              <div className="dish-card-top">
                <span className="dish-cat-pill">
                  {r.cat || r.category || "Classics"}
                </span>
                <span className="dish-diff-pill">
                  <Flame size={12} />
                  {difficultyLabel(r.difficulty)}
                </span>
              </div>

              {/* Bottom Dish Content over Gradient */}
              <div className="dish-card-bottom">
                <h3 className="dish-card-title">{title}</h3>

                <div className="dish-card-meta">
                  <span className="dish-meta-chip">
                    <Clock size={13} />
                    {lang === "ar" ? `تتعمل في ${totalTime} د` : `${totalTime} mins`}
                  </span>
                  <span className="dish-meta-chip">
                    <Users size={13} />
                    {lang === "ar" ? `${servings} أفراد` : `${servings} srv`}
                  </span>
                  <span className="dish-arrow-btn" aria-hidden="true">
                    <ArrowUpRight size={15} />
                  </span>
                </div>
                <span className="recipe-image-credit">
                  {imageEntry?.status === "verified"
                    ? `${imageEntry.attribution} · ${imageEntry.license}`
                    : lang === "ar" ? "الصورة لم يتم التحقق منها بعد" : "Photo not verified yet"}
                </span>
              </div>
            </Link>
          );
        })}

        {!list.length && (
          <div className="muted" style={{ gridColumn: "1 / -1", textAlign: "center", padding: "3.5rem 1rem" }}>
            <p style={{ margin: "0 0 12px" }}>
              {lang === "ar"
                ? "لم نجد وصفة مطابقة لبحثك في هذا التصنيف."
                : "No recipe found matching your criteria in this category."}
            </p>
            {cat !== "All" && allCatMatchesCount > 0 && (
              <button type="button" className="btn sm" onClick={() => setCat("All")}>
                {lang === "ar"
                  ? `عرض ${allCatMatchesCount} نتيجة في جميع الأكلات`
                  : `Show ${allCatMatchesCount} matches in All Dishes`}
              </button>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
