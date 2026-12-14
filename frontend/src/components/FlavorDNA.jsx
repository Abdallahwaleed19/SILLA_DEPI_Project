import { useMemo, useState } from "react";
import { computeFlavorDNA, getFlavorSummaryLabel } from "../utils/flavorDNA";

/**
 * SILLA Flavor DNA Visualization
 * variant="compact": slim editorial spectrum bar for recipe cards
 * variant="full": interactive radial/organic profile for recipe detail pages
 */
export default function FlavorDNA({
  recipe,
  dna: precomputedDna,
  lang = "en",
  variant = "compact",
  darkSurface = false,
}) {
  const dna = useMemo(
    () => precomputedDna || computeFlavorDNA(recipe),
    [precomputedDna, recipe]
  );
  const [activeKey, setActiveKey] = useState(null);

  const activeDims = dna.dimensions.filter((d) => d.active);
  const summary = getFlavorSummaryLabel(dna, lang);

  if (variant === "compact") {
    if (activeDims.length === 0) return null;
    const total = activeDims.reduce((sum, d) => sum + d.value, 0) || 1;
    return (
      <div
        className="flavor-dna-compact"
        aria-label={lang === "ar" ? `بصمة النكهة: ${summary}` : `Flavor DNA: ${summary}`}
      >
        <div className="flavor-dna-compact-head">
          <span
            className="flavor-dna-kicker"
            style={{ color: darkSurface ? "rgba(255,255,255,0.78)" : "var(--ink)" }}
          >
            {lang === "ar" ? "بصمة النكهة" : "FLAVOR DNA"}
          </span>
          <span
            className="flavor-dna-summary"
            style={{ color: darkSurface ? "#fff" : "var(--ink)" }}
          >
            {summary}
          </span>
        </div>
        <div className="flavor-dna-bar" role="presentation">
          {activeDims.map((dim) => (
            <span
              key={dim.key}
              className="flavor-dna-seg"
              style={{
                width: `${Math.max(12, Math.round((dim.value / total) * 100))}%`,
                background: dim.color,
              }}
              title={`${lang === "ar" ? dim.ar : dim.en}: ${dim.value}%`}
            />
          ))}
        </div>
      </div>
    );
  }

  // Full interactive radial Flavor DNA visualization
  const size = 240;
  const cx = size / 2;
  const cy = size / 2;
  const maxR = 82;
  const count = dna.dimensions.length;

  const points = dna.dimensions.map((d, i) => {
    const angle = (-Math.PI / 2) + (i * 2 * Math.PI) / count;
    const r = d.active ? (d.value / 100) * maxR : 8;
    const x = cx + r * Math.cos(angle);
    const y = cy + r * Math.sin(angle);
    const lx = cx + (maxR + 24) * Math.cos(angle);
    const ly = cy + (maxR + 24) * Math.sin(angle);
    return { ...d, x, y, lx, ly, angle };
  });

  const polygonPath = points.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ") + " Z";
  const selectedDim = points.find((p) => p.key === activeKey) || dna.dominant[0] || points[0];

  return (
    <div className="flavor-dna-card">
      <div className="flavor-dna-header">
        <div>
          <span className="flavor-dna-eyebrow">SILLA FLAVOR DNA</span>
          <h3 className="flavor-dna-title">
            {lang === "ar" ? "البصمة الذوقية للوصفة" : "Culinary Flavor Fingerprint"}
          </h3>
        </div>
        <span className="flavor-dna-pill">{summary}</span>
      </div>

      <div className="flavor-dna-body">
        <div className="flavor-dna-chart-wrap">
          <svg
            viewBox={`0 0 ${size} ${size}`}
            className="flavor-dna-svg"
            role="img"
            aria-label={lang === "ar" ? "مخطط بصمة النكهة" : "Flavor DNA radial chart"}
          >
            <defs>
              <radialGradient id="sillaFlavorAura" cx="50%" cy="50%" r="55%">
                <stop offset="0%" stopColor={selectedDim?.color || "#244A3A"} stopOpacity="0.45" />
                <stop offset="100%" stopColor="#244A3A" stopOpacity="0.06" />
              </radialGradient>
            </defs>

            {/* Concentric guide rings */}
            {[0.33, 0.66, 1].map((scale, idx) => (
              <circle
                key={idx}
                cx={cx}
                cy={cy}
                r={maxR * scale}
                fill="none"
                stroke="rgba(36, 74, 58, 0.12)"
                strokeDasharray={idx < 2 ? "3 3" : undefined}
              />
            ))}

            {/* Axis lines */}
            {points.map((p) => (
              <line
                key={`axis-${p.key}`}
                x1={cx}
                y1={cy}
                x2={cx + maxR * Math.cos(p.angle)}
                y2={cy + maxR * Math.sin(p.angle)}
                stroke="rgba(36, 74, 58, 0.14)"
                strokeWidth="1"
              />
            ))}

            {/* Flavor DNA organic shape */}
            <path
              d={polygonPath}
              fill="url(#sillaFlavorAura)"
              stroke="var(--green)"
              strokeWidth="2"
              strokeLinejoin="round"
              className="flavor-dna-polygon"
            />

            {/* Dimension nodes & labels */}
            {points.map((p) => {
              const isSelected = activeKey === p.key;
              return (
                <g
                  key={p.key}
                  className="flavor-dna-node-group"
                  onClick={() => setActiveKey(isSelected ? null : p.key)}
                  style={{ cursor: "pointer" }}
                >
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={isSelected ? 7 : p.active ? 5 : 3}
                    fill={p.active ? p.color : "rgba(36,74,58,0.22)"}
                    stroke="#fff"
                    strokeWidth="1.5"
                  />
                  <text
                    x={p.lx}
                    y={p.ly}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fontSize="9.5"
                    fontWeight={isSelected ? "800" : "600"}
                    fill={p.active ? "var(--ink)" : "rgba(48,52,47,0.45)"}
                  >
                    {lang === "ar" ? p.ar : p.en}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>

        <div className="flavor-dna-meters">
          {dna.dimensions.map((d) => {
            const isSelected = activeKey === d.key;
            return (
              <button
                key={d.key}
                type="button"
                className={`flavor-meter-row ${isSelected ? "is-active" : ""}`}
                onClick={() => setActiveKey(isSelected ? null : d.key)}
              >
                <div className="flavor-meter-top">
                  <span className="flavor-meter-dot" style={{ background: d.active ? d.color : "#cbd5e1" }} />
                  <span className="flavor-meter-name">{lang === "ar" ? d.ar : d.en}</span>
                  <span className="flavor-meter-val">
                    {d.active ? `${d.value}%` : lang === "ar" ? "غير بارز" : "Low / Absent"}
                  </span>
                </div>
                <div className="flavor-meter-track">
                  <div
                    className="flavor-meter-fill"
                    style={{
                      width: `${d.active ? d.value : 0}%`,
                      background: d.color,
                    }}
                  />
                </div>
              </button>
            );
          })}

          <p className="flavor-dna-disclaimer">
            {lang === "ar"
              ? dna.confidence === "ingredients"
                ? "تقدير ذوقي محسوب من المكونات والكميات الفعلية للوصفة (ليس بيانات غذائية مخبرية)."
                : "تقدير ذوقي أولي مبني على تصنيف الوصفة ومكوناتها المتاحة."
              : dna.confidence === "ingredients"
              ? "Estimated flavor profile derived from actual recipe ingredients & quantities (distinct from verified nutrition data)."
              : "Estimated flavor profile derived from available recipe metadata (distinct from verified nutrition data)."}
          </p>
        </div>
      </div>
    </div>
  );
}
