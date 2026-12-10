import { useMemo } from "react";
import { Clock, Users, Flame, ArrowUpRight } from "lucide-react";
import { getRecipeTheme } from "../utils/recipeThemes";
import { computeFlavorDNA } from "../utils/flavorDNA";
import FlavorDNA from "./FlavorDNA";

/**
 * SILLA Editorial Recipe Cover (RecipeCover.jsx)
 * Replaces stock/mismatched dish photographs with deterministic, culinary-editorial
 * visual compositions driven by cuisine, category, ingredients, and Flavor DNA.
 *
 * density: "card" | "compact" | "hero" | "mini"
 */
function DecorativeGeometry({ geometry, accent, darkText }) {
  const strokeColor = darkText ? "rgba(25, 42, 34, 0.14)" : "rgba(255, 255, 255, 0.18)";
  const fillSoft = darkText ? "rgba(25, 42, 34, 0.05)" : "rgba(255, 255, 255, 0.07)";

  switch (geometry) {
    case "concentric-orbit":
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <circle cx="155" cy="45" r="78" fill="none" stroke={strokeColor} strokeWidth="1.2" />
          <circle cx="155" cy="45" r="52" fill={fillSoft} stroke={strokeColor} strokeDasharray="4 4" />
          <circle cx="155" cy="45" r="24" fill="none" stroke={accent} strokeOpacity="0.4" strokeWidth="2" />
        </svg>
      );
    case "diagonal-ribbon":
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <path d="M-20 150 L160 -20 L220 -20 L40 190 Z" fill={fillSoft} />
          <line x1="0" y1="170" x2="180" y2="-10" stroke={accent} strokeOpacity="0.35" strokeWidth="1.5" />
          <circle cx="145" cy="55" r="14" fill="none" stroke={strokeColor} strokeWidth="1.5" />
        </svg>
      );
    case "botanical-grid":
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <path d="M120 10 Q175 10 175 65 Q120 65 120 10 Z" fill={fillSoft} stroke={strokeColor} />
          <path d="M145 45 Q190 45 190 95 Q145 95 145 45 Z" fill="none" stroke={accent} strokeOpacity="0.38" />
          <line x1="110" y1="15" x2="185" y2="90" stroke={strokeColor} strokeWidth="1" />
        </svg>
      );
    case "horizon-wave":
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <path d="M0 135 Q65 95 130 130 T200 115 L200 200 L0 200 Z" fill={fillSoft} />
          <path d="M0 150 Q70 115 140 145 T200 135" fill="none" stroke={accent} strokeOpacity="0.35" strokeWidth="1.5" />
        </svg>
      );
    case "minimal-frame":
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <rect x="18" y="18" width="164" height="164" rx="18" fill="none" stroke={strokeColor} strokeWidth="1" />
          <circle cx="160" cy="40" r="18" fill={fillSoft} />
        </svg>
      );
    case "arch-strata":
    default:
      return (
        <svg className="cover-geo" viewBox="0 0 200 200" aria-hidden="true">
          <path d="M90 190 L90 75 A55 55 0 0 1 200 75 L200 190 Z" fill={fillSoft} stroke={strokeColor} />
          <circle cx="145" cy="70" r="26" fill="none" stroke={accent} strokeOpacity="0.35" strokeWidth="1.5" />
        </svg>
      );
  }
}

export default function RecipeCover({
  recipe,
  lang = "en",
  density = "card",
  showArrow = true,
  className = "",
}) {
  const theme = useMemo(() => getRecipeTheme(recipe), [recipe]);
  const dna = useMemo(() => computeFlavorDNA(recipe), [recipe]);

  if (!recipe) return null;

  const { palette, geometry, angle } = theme;
  const title =
    lang === "ar"
      ? recipe.ar || recipe.recipe_name_ar || recipe.en || recipe.recipe_name_en
      : recipe.en || recipe.recipe_name_en || recipe.ar || recipe.recipe_name_ar;
  const category = recipe.cat || recipe.category || "Classics";
  const cuisine = recipe.cuisine || "Egyptian";
  const prep = recipe.prep ?? recipe.prep_time_min;
  const cook = recipe.cook ?? recipe.cook_time_min;
  const totalTime = (Number(prep) || 15) + (Number(cook) || 25);
  const servings = recipe.servings || recipe.base_servings || 4;
  const difficulty = recipe.difficulty || "Medium";
  const shortDesc =
    lang === "ar"
      ? recipe.description_ar || recipe.description
      : recipe.description || recipe.description_ar;

  const diffLabel = (() => {
    const d = String(difficulty).toLowerCase();
    if (d.includes("easy")) return lang === "ar" ? "سهلة" : "Easy";
    if (d.includes("hard")) return lang === "ar" ? "متقدمة" : "Hard";
    return lang === "ar" ? "متوسطة" : "Medium";
  })();

  const bgGradient = `linear-gradient(${angle}deg, ${palette.bgStart} 0%, ${palette.bgMid} 56%, ${palette.bgEnd} 100%)`;

  if (density === "mini") {
    return (
      <div
        className={`recipe-cover-mini ${className}`}
        style={{
          background: bgGradient,
          color: palette.ink,
          borderColor: palette.border,
        }}
        aria-hidden="true"
      >
        <DecorativeGeometry
          geometry={geometry}
          accent={palette.accent}
          darkText={palette.darkTextOnCover}
        />
        <span className="cover-mini-monogram" style={{ color: palette.accent }}>
          SILLA
        </span>
        <span className="cover-mini-cuisine" style={{ color: palette.ink }}>
          {cuisine.slice(0, 3).toUpperCase()}
        </span>
      </div>
    );
  }

  return (
    <div
      className={`recipe-cover recipe-cover--${density} ${className}`}
      style={{
        background: bgGradient,
        color: palette.ink,
        borderColor: palette.border,
      }}
    >
      <DecorativeGeometry
        geometry={geometry}
        accent={palette.accent}
        darkText={palette.darkTextOnCover}
      />

      {/* Top Editorial Header */}
      <div className="recipe-cover-top">
        <div className="recipe-cover-badges">
          <span
            className="cover-pill"
            style={{
              background: palette.surface,
              color: palette.ink,
              borderColor: palette.border,
            }}
          >
            {cuisine} · {category}
          </span>
          {difficulty && (
            <span
              className="cover-pill cover-pill--accent"
              style={{
                background: palette.accentSoft,
                color: palette.ink,
                borderColor: palette.border,
              }}
            >
              <Flame size={11} />
              {diffLabel}
            </span>
          )}
        </div>
        <span
          className="cover-brand-mark"
          style={{
            color: palette.mutedInk,
            borderColor: palette.border,
          }}
        >
          SILLA
        </span>
      </div>

      {/* Center / Bottom Editorial Title & Metadata */}
      <div className="recipe-cover-body">
        <h3 className="recipe-cover-title" style={{ color: palette.ink }}>
          {title}
        </h3>

        {density === "hero" && shortDesc && (
          <p className="recipe-cover-desc" style={{ color: palette.mutedInk }}>
            {shortDesc}
          </p>
        )}

        <FlavorDNA
          recipe={recipe}
          dna={dna}
          lang={lang}
          variant="compact"
          darkSurface={!palette.darkTextOnCover}
        />

        <div className="recipe-cover-meta">
          <span
            className="cover-meta-chip"
            style={{
              background: palette.surface,
              color: palette.ink,
            }}
          >
            <Clock size={12} />
            {prep && cook
              ? lang === "ar"
                ? `${totalTime} د (${prep}+${cook})`
                : `${totalTime}m (${prep}+${cook})`
              : lang === "ar"
              ? `${totalTime} د`
              : `${totalTime} mins`}
          </span>

          <span
            className="cover-meta-chip"
            style={{
              background: palette.surface,
              color: palette.ink,
            }}
          >
            <Users size={12} />
            {lang === "ar" ? `${servings} أفراد` : `${servings} srv`}
          </span>

          {showArrow && density !== "hero" && (
            <span
              className="cover-arrow-btn"
              style={{ background: palette.accent, color: "#fff" }}
              aria-hidden="true"
            >
              <ArrowUpRight size={14} />
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
