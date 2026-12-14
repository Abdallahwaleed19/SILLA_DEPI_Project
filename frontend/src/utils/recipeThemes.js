/**
 * SILLA Visual Theme Engine (recipeThemes.js)
 * Deterministic culinary editorial theme selection based on recipe metadata.
 * No random styling, no external image dependencies.
 */

export function hashRecipeSeed(recipe) {
  const raw = `${recipe?.recipe_id || recipe?.id || ""}|${
    recipe?.recipe_name_en || recipe?.en || ""
  }|${recipe?.cuisine || ""}|${recipe?.category || recipe?.cat || ""}`;
  let h = 2166136261;
  for (let i = 0; i < raw.length; i++) {
    h ^= raw.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

const GEOMETRIES = [
  "arch-strata",
  "concentric-orbit",
  "diagonal-ribbon",
  "botanical-grid",
  "horizon-wave",
  "minimal-frame",
];

const THEME_FAMILIES = {
  egyptian: [
    {
      name: "Terracotta & Sandstone",
      bgStart: "#F5E8D7",
      bgMid: "#EAD2B5",
      bgEnd: "#B85D3B",
      surface: "rgba(255, 250, 243, 0.88)",
      ink: "#2F1D14",
      mutedInk: "#6E4A39",
      accent: "#B85D3B",
      accentSoft: "rgba(184, 93, 59, 0.16)",
      border: "rgba(184, 93, 59, 0.28)",
      darkTextOnCover: true,
    },
    {
      name: "Nile Olive & Ochre",
      bgStart: "#F2EFE3",
      bgMid: "#DCE0C8",
      bgEnd: "#4D613C",
      surface: "rgba(253, 252, 247, 0.88)",
      ink: "#1E2A1A",
      mutedInk: "#4E5F45",
      accent: "#C28B37",
      accentSoft: "rgba(194, 139, 55, 0.18)",
      border: "rgba(77, 97, 60, 0.25)",
      darkTextOnCover: true,
    },
    {
      name: "Warm Spice & Umber",
      bgStart: "#4A2E23",
      bgMid: "#6D412F",
      bgEnd: "#B66E41",
      surface: "rgba(38, 22, 16, 0.72)",
      ink: "#FAF3EA",
      mutedInk: "#E6D2BE",
      accent: "#E5A84B",
      accentSoft: "rgba(229, 168, 75, 0.22)",
      border: "rgba(229, 168, 75, 0.35)",
      darkTextOnCover: false,
    },
  ],
  italian: [
    {
      name: "Cream & San Marzano",
      bgStart: "#FBF6EE",
      bgMid: "#F3E4D5",
      bgEnd: "#B93829",
      surface: "rgba(255, 252, 248, 0.9)",
      ink: "#2A1815",
      mutedInk: "#6B433C",
      accent: "#B93829",
      accentSoft: "rgba(185, 56, 41, 0.14)",
      border: "rgba(185, 56, 41, 0.26)",
      darkTextOnCover: true,
    },
    {
      name: "Tuscan Linen & Sage",
      bgStart: "#F7F3EA",
      bgMid: "#E8DFCE",
      bgEnd: "#6B7C59",
      surface: "rgba(255, 253, 249, 0.9)",
      ink: "#222B1E",
      mutedInk: "#5A664E",
      accent: "#9E3B2B",
      accentSoft: "rgba(158, 59, 43, 0.14)",
      border: "rgba(107, 124, 89, 0.28)",
      darkTextOnCover: true,
    },
    {
      name: "Amalfi Parchment & Olive",
      bgStart: "#EFE5D6",
      bgMid: "#DFC9AF",
      bgEnd: "#8E3B2E",
      surface: "rgba(253, 249, 242, 0.88)",
      ink: "#2B1E19",
      mutedInk: "#6A5043",
      accent: "#465D3B",
      accentSoft: "rgba(70, 93, 59, 0.16)",
      border: "rgba(142, 59, 46, 0.25)",
      darkTextOnCover: true,
    },
  ],
  asian: [
    {
      name: "Crimson & Charcoal",
      bgStart: "#1F2225",
      bgMid: "#3B1E20",
      bgEnd: "#8E2424",
      surface: "rgba(25, 27, 30, 0.78)",
      ink: "#FBF7F0",
      mutedInk: "#DDD0C4",
      accent: "#D4A44A",
      accentSoft: "rgba(212, 164, 74, 0.22)",
      border: "rgba(212, 164, 74, 0.35)",
      darkTextOnCover: false,
    },
    {
      name: "Saffron & Obsidian",
      bgStart: "#262322",
      bgMid: "#4E2A22",
      bgEnd: "#A9442A",
      surface: "rgba(30, 26, 25, 0.76)",
      ink: "#FFF9F2",
      mutedInk: "#E6D6C7",
      accent: "#E3B252",
      accentSoft: "rgba(227, 178, 82, 0.2)",
      border: "rgba(227, 178, 82, 0.32)",
      darkTextOnCover: false,
    },
  ],
  dessert: [
    {
      name: "Rosewater & Caramel",
      bgStart: "#FCF3F3",
      bgMid: "#F5DADF",
      bgEnd: "#B86F38",
      surface: "rgba(255, 251, 251, 0.9)",
      ink: "#361F1B",
      mutedInk: "#754E46",
      accent: "#B86F38",
      accentSoft: "rgba(184, 111, 56, 0.15)",
      border: "rgba(184, 111, 56, 0.26)",
      darkTextOnCover: true,
    },
    {
      name: "Vanilla & Pistachio",
      bgStart: "#FCF8EE",
      bgMid: "#EFE2C8",
      bgEnd: "#C98A4B",
      surface: "rgba(255, 253, 248, 0.9)",
      ink: "#2F2419",
      mutedInk: "#6F5943",
      accent: "#7C9464",
      accentSoft: "rgba(124, 148, 100, 0.16)",
      border: "rgba(201, 138, 75, 0.28)",
      darkTextOnCover: true,
    },
  ],
  seafood: [
    {
      name: "Coastal Cream & Ocean",
      bgStart: "#F2F6F7",
      bgMid: "#D5E4EA",
      bgEnd: "#204E63",
      surface: "rgba(250, 253, 254, 0.9)",
      ink: "#122B38",
      mutedInk: "#436778",
      accent: "#204E63",
      accentSoft: "rgba(32, 78, 99, 0.15)",
      border: "rgba(32, 78, 99, 0.25)",
      darkTextOnCover: true,
    },
    {
      name: "Deep Harbor & Sand",
      bgStart: "#183645",
      bgMid: "#234F63",
      bgEnd: "#3E7082",
      surface: "rgba(18, 43, 56, 0.74)",
      ink: "#F4FAFC",
      mutedInk: "#C8DEE6",
      accent: "#E2BA78",
      accentSoft: "rgba(226, 186, 120, 0.22)",
      border: "rgba(226, 186, 120, 0.34)",
      darkTextOnCover: false,
    },
  ],
  breakfast: [
    {
      name: "Morning Butter & Sage",
      bgStart: "#FDF9E7",
      bgMid: "#F5E8B8",
      bgEnd: "#5C755E",
      surface: "rgba(255, 254, 248, 0.9)",
      ink: "#232F24",
      mutedInk: "#546655",
      accent: "#516B56",
      accentSoft: "rgba(81, 107, 86, 0.15)",
      border: "rgba(81, 107, 86, 0.26)",
      darkTextOnCover: true,
    },
    {
      name: "Sunlit Honey & Herb",
      bgStart: "#FAF6E4",
      bgMid: "#EBDFB3",
      bgEnd: "#7E946E",
      surface: "rgba(255, 253, 245, 0.9)",
      ink: "#262E22",
      mutedInk: "#5B6852",
      accent: "#C48A2C",
      accentSoft: "rgba(196, 138, 44, 0.16)",
      border: "rgba(126, 148, 110, 0.28)",
      darkTextOnCover: true,
    },
  ],
  grilled: [
    {
      name: "Ember & Burnt Orange",
      bgStart: "#241915",
      bgMid: "#43281E",
      bgEnd: "#C85A28",
      surface: "rgba(32, 21, 17, 0.78)",
      ink: "#FDF6EE",
      mutedInk: "#E4CBB9",
      accent: "#EA7A3D",
      accentSoft: "rgba(234, 122, 61, 0.22)",
      border: "rgba(234, 122, 61, 0.35)",
      darkTextOnCover: false,
    },
    {
      name: "Smoked Oak & Copper",
      bgStart: "#2D211B",
      bgMid: "#573726",
      bgEnd: "#B4532A",
      surface: "rgba(38, 27, 21, 0.76)",
      ink: "#FFF8F1",
      mutedInk: "#DFC8B8",
      accent: "#E5A84B",
      accentSoft: "rgba(229, 168, 75, 0.22)",
      border: "rgba(229, 168, 75, 0.32)",
      darkTextOnCover: false,
    },
  ],
  vegetarian: [
    {
      name: "Botanical Olive & Earth",
      bgStart: "#F3F6EE",
      bgMid: "#DCE6CE",
      bgEnd: "#3E6247",
      surface: "rgba(251, 253, 248, 0.9)",
      ink: "#1A2E22",
      mutedInk: "#4A6453",
      accent: "#3E6247",
      accentSoft: "rgba(62, 98, 71, 0.15)",
      border: "rgba(62, 98, 71, 0.26)",
      darkTextOnCover: true,
    },
    {
      name: "Herb Garden & Neutral",
      bgStart: "#EEF2E6",
      bgMid: "#CFD9BE",
      bgEnd: "#6B7F47",
      surface: "rgba(252, 254, 249, 0.9)",
      ink: "#1F2A1A",
      mutedInk: "#54634A",
      accent: "#6B7F47",
      accentSoft: "rgba(107, 127, 71, 0.16)",
      border: "rgba(107, 127, 71, 0.28)",
      darkTextOnCover: true,
    },
  ],
  fallback: [
    {
      name: "Editorial Ivory & Forest",
      bgStart: "#F6F3EB",
      bgMid: "#E5E9DF",
      bgEnd: "#244A3A",
      surface: "rgba(255, 253, 249, 0.9)",
      ink: "#1B2E25",
      mutedInk: "#4F645A",
      accent: "#244A3A",
      accentSoft: "rgba(36, 74, 58, 0.14)",
      border: "rgba(36, 74, 58, 0.25)",
      darkTextOnCover: true,
    },
    {
      name: "Warm Bistro Slate",
      bgStart: "#23362E",
      bgMid: "#2F4A3E",
      bgEnd: "#5A7666",
      surface: "rgba(27, 43, 36, 0.78)",
      ink: "#FAF7F0",
      mutedInk: "#D3DED7",
      accent: "#E5A84B",
      accentSoft: "rgba(229, 168, 75, 0.2)",
      border: "rgba(229, 168, 75, 0.34)",
      darkTextOnCover: false,
    },
  ],
};

function detectThemeFamily(recipe) {
  const cuisine = (recipe?.cuisine || "").toLowerCase();
  const category = (recipe?.category || recipe?.cat || "").toLowerCase();
  const text = `${recipe?.recipe_name_en || recipe?.en || ""} ${
    recipe?.recipe_name_ar || recipe?.ar || ""
  } ${recipe?.description || ""} ${recipe?.description_ar || ""}`.toLowerCase();

  if (category.includes("dessert")) return "dessert";
  if (category.includes("seafood") || cuisine.includes("seafood")) return "seafood";
  if (category.includes("breakfast")) return "breakfast";

  if (
    /(grill|kebab|kofta|shish|bbq|charcoal|roast|shawarma|مشوي|كفتة|كباب|شوي|فحم|شاورما)/.test(
      text
    )
  ) {
    return "grilled";
  }

  if (
    category.includes("salad") ||
    /(molokhia|lentil|koshari|foul|falafel|taameya|salad|vegetarian|vegan|ملوخية|عدس|كشري|فول|طعمية|سلطة)/.test(
      text
    )
  ) {
    return "vegetarian";
  }

  if (/(italian|mediterranean|greek|french|european)/.test(cuisine)) return "italian";
  if (/(indian|asian|thai|chinese|japanese|mexican)/.test(cuisine)) return "asian";
  if (/(egyptian|middle eastern|levantine|arabian|yemeni)/.test(cuisine)) return "egyptian";

  if (category.includes("beverage")) return "dessert";
  return "fallback";
}

export function getRecipeTheme(recipe) {
  const seed = hashRecipeSeed(recipe);
  const familyKey = detectThemeFamily(recipe);
  const variants = THEME_FAMILIES[familyKey] || THEME_FAMILIES.fallback;
  const palette = variants[seed % variants.length];
  const geometry = GEOMETRIES[(seed >>> 3) % GEOMETRIES.length];
  const angle = 125 + ((seed >>> 6) % 45);
  const accentRotation = ((seed >>> 9) % 360);

  return {
    family: familyKey,
    palette,
    geometry,
    angle,
    accentRotation,
    seed,
  };
}
