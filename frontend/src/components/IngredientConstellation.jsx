import { useMemo, useState } from "react";

/**
 * SILLA Ingredient Constellation
 * Editorial typographic & geometric diagram using ONLY real recipe ingredients.
 * Never invents or displays placeholder ingredients.
 */
export default function IngredientConstellation({
  ingredients = [],
  lang = "en",
  accentColor = "#244A3A",
}) {
  const [selectedIdx, setSelectedIdx] = useState(0);

  const nodes = useMemo(() => {
    if (!Array.isArray(ingredients) || ingredients.length === 0) return [];
    // Sort by relative prominence (larger gram/ml quantities or non-optional first), cap at 8 for clean geometry
    const sorted = [...ingredients]
      .filter((ing) => ing && (ing.name || ing.canonical_name_en || ing.original_name))
      .sort((a, b) => {
        const optA = a.is_optional ? 1 : 0;
        const optB = b.is_optional ? 1 : 0;
        if (optA !== optB) return optA - optB;
        return (Number(b.quantity) || 0) - (Number(a.quantity) || 0);
      })
      .slice(0, 8);

    return sorted.map((ing, idx) => {
      const label =
        ing.name ||
        (lang === "ar"
          ? ing.canonical_name_ar || ing.original_name
          : ing.canonical_name_en || ing.original_name);
      return {
        id: ing.id || ing.ingredient_id || idx,
        label,
        quantity: ing.quantity,
        unit: ing.unit || "",
        isPrimary: idx === 0,
        isAtHome: Boolean(ing.isAtHome),
      };
    });
  }, [ingredients, lang]);

  if (nodes.length === 0) {
    return null;
  }

  const primary = nodes[0];
  const satellites = nodes.slice(1);
  const activeNode = nodes[selectedIdx] || primary;

  // Radial coordinates for SVG constellation lines (viewBox 0 0 360 220)
  const cx = 180;
  const cy = 110;
  const satCoords = satellites.map((sat, i) => {
    const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / Math.max(1, satellites.length);
    const rx = 122;
    const ry = 76;
    return {
      ...sat,
      idx: i + 1,
      x: cx + rx * Math.cos(angle),
      y: cy + ry * Math.sin(angle),
    };
  });

  return (
    <div className="constellation-card">
      <div className="constellation-header">
        <div>
          <span className="flavor-dna-eyebrow">INGREDIENT CONSTELLATION</span>
          <h3 className="flavor-dna-title">
            {lang === "ar" ? "خريطة المكونات الأساسية" : "Culinary Ingredient Constellation"}
          </h3>
        </div>
        <span className="constellation-active-pill" style={{ borderColor: accentColor }}>
          <b>{activeNode.label}</b>
          {activeNode.quantity ? ` · ${activeNode.quantity} ${activeNode.unit}` : ""}
        </span>
      </div>

      <div className="constellation-stage">
        <svg
          viewBox="0 0 360 220"
          className="constellation-svg"
          role="img"
          aria-label={lang === "ar" ? "خريطة المكونات" : "Ingredient constellation diagram"}
        >
          {/* Subtle orbital ring */}
          <ellipse
            cx={cx}
            cy={cy}
            rx={122}
            ry={76}
            fill="none"
            stroke="rgba(36, 74, 58, 0.1)"
            strokeDasharray="4 4"
          />

          {/* Connecting lines from primary ingredient to secondary nodes */}
          {satCoords.map((sat) => (
            <line
              key={`line-${sat.id}`}
              x1={cx}
              y1={cy}
              x2={sat.x}
              y2={sat.y}
              stroke={selectedIdx === sat.idx ? accentColor : "rgba(36, 74, 58, 0.2)"}
              strokeWidth={selectedIdx === sat.idx ? "1.8" : "1"}
              className="constellation-line"
            />
          ))}

          {/* Satellite nodes */}
          {satCoords.map((sat) => {
            const isSel = selectedIdx === sat.idx;
            return (
              <g
                key={`node-${sat.id}`}
                onClick={() => setSelectedIdx(sat.idx)}
                style={{ cursor: "pointer" }}
              >
                <circle
                  cx={sat.x}
                  cy={sat.y}
                  r={isSel ? 7 : 4.5}
                  fill={sat.isAtHome ? "#10b981" : isSel ? accentColor : "#fff"}
                  stroke={accentColor}
                  strokeWidth="2"
                />
              </g>
            );
          })}

          {/* Primary center node */}
          <g onClick={() => setSelectedIdx(0)} style={{ cursor: "pointer" }}>
            <circle
              cx={cx}
              cy={cy}
              r={selectedIdx === 0 ? 14 : 11}
              fill={accentColor}
              opacity="0.16"
            />
            <circle cx={cx} cy={cy} r={6.5} fill={accentColor} />
          </g>
        </svg>

        {/* Typographic overlay labels positioned cleanly */}
        <button
          type="button"
          className={`constellation-primary-label ${selectedIdx === 0 ? "is-selected" : ""}`}
          onClick={() => setSelectedIdx(0)}
          style={{ borderColor: accentColor }}
        >
          <span className="constellation-role">
            {lang === "ar" ? "المكون الرئيسي" : "PRIMARY"}
          </span>
          <strong>{primary.label}</strong>
        </button>

        <div className="constellation-sat-pills">
          {satCoords.map((sat) => (
            <button
              key={`pill-${sat.id}`}
              type="button"
              className={`constellation-sat-pill ${selectedIdx === sat.idx ? "is-selected" : ""}`}
              onClick={() => setSelectedIdx(sat.idx)}
            >
              <span
                className="constellation-dot"
                style={{ background: sat.isAtHome ? "#10b981" : accentColor }}
              />
              <span>{sat.label}</span>
              {sat.quantity ? (
                <small>
                  {sat.quantity}
                  {sat.unit}
                </small>
              ) : null}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
