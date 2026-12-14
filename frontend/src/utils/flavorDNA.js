/**
 * SILLA Flavor DNA Engine (flavorDNA.js)
 * Deterministic, transparent flavor profile estimation from actual recipe
 * ingredients, quantities, categories, cuisines, and descriptive metadata.
 * Note: Flavor DNA represents estimated culinary flavor characteristics,
 * distinct from verified nutritional data.
 */

export const FLAVOR_DIMENSIONS = [
  { key: "sweetness", en: "Sweetness", ar: "حلاوة", color: "#D9777F" },
  { key: "spiciness", en: "Spiciness", ar: "حرارة وتوابل", color: "#C85A28" },
  { key: "savory", en: "Savory", ar: "نكهة غنية", color: "#7C4D32" },
  { key: "creaminess", en: "Creaminess", ar: "قوام كريمي", color: "#D4A44A" },
  { key: "freshness", en: "Freshness", ar: "انتعاش", color: "#3D7A5A" },
];

const RULES = {
  sweetness: [
    [/sugar|honey|syrup|caramel|molasses|سكر|عسل|شربات|كراميل/, 34],
    [/vanilla|cinnamon|date|raisin|fig|apricot|mango|strawberry|chocolate|cocoa|فانيليا|قرفة|بلح|تمر|زبيب|شوكولاتة/, 26],
    [/dessert|cake|basbousa|kunafa|baklava|halwa|pudding|sweet|بسبوسة|كنافة|بقلاوة|مهلبية|أم علي|حلو/, 28],
    [/beverage|juice|smoothie|عصير|مشروب/, 18],
  ],
  spiciness: [
    [/chili|chilli|cayenne|jalapeno|hot pepper|harissa|شطة|فلفل حار|هريسة/, 38],
    [/cumin|coriander|paprika|turmeric|curry|masala|tikka|ginger|cardamom|clove|كمون|كزبرة|بابريكا|كاري|زنجبيل|حبهان|قرنفل/, 24],
    [/black pepper|garlic|mustard|فلفل أسود|ثوم|خردل/, 15],
    [/indian|mexican|spicy|hawawshi|sujuk|سجق|حواوشي|حار/, 22],
  ],
  savory: [
    [/beef|lamb|chicken|duck|liver|kofta|kebab|meat|poultry|لحم|ضاني|دجاج|فراخ|كبدة|كفتة|كباب/, 32],
    [/broth|stock|tomato paste|soy|mushroom|anchovy|parmesan|cheddar|مرقة|صلصة|طماطم|مشروم|جبن/, 24],
    [/onion|garlic|olive oil|roast|grill|stew|tagine|بصل|ثوم|طاجن|مشوي/, 18],
    [/main course|soup|appetizer|fish|shrimp|seafood|سمك|جمبري/, 20],
  ],
  creaminess: [
    [/heavy cream|cream|bechamel|béchamel|mascarpone|ricotta|قشطة|كريمة|بشاميل/, 36],
    [/butter|ghee|samna|milk|yogurt|labneh|tahini|coconut milk|زبدة|سمن|لبن|حليب|زبادي|طحينة/, 26],
    [/cheese|mozzarella|feta|cream cheese|جبنة|موتزاريلا|فيتا/, 24],
    [/mayo|egg yolk|avocado|مايونيز|أفوكادو/, 18],
  ],
  freshness: [
    [/lemon|lime|citrus|orange|vinegar|sumac|ليمون|برتقالي|خل|سماق/, 32],
    [/mint|parsley|cilantro|dill|basil|arugula|scallion|نعناع|بقدونس|كزبرة خضراء|شبت|ريحان|جرجير/, 28],
    [/cucumber|tomato|lettuce|bell pepper|celery|خيار|خس|فلفل ألوان/, 20],
    [/salad|seafood|ceviche|grilled|سلطة|طازج/, 18],
  ],
};

function normalizeUnitWeight(qty, unit) {
  const q = Number(qty) || 1;
  const u = (unit || "").toLowerCase();
  if (u === "g" || u === "ml") return Math.min(2.2, Math.max(0.5, q / 150));
  if (u === "kg" || u === "l") return Math.min(2.5, Math.max(0.8, q * 1.6));
  if (u === "tbsp" || u === "cup") return Math.min(1.8, Math.max(0.6, q * 0.65));
  return Math.min(1.6, Math.max(0.7, 0.8 + q * 0.15));
}

export function computeFlavorDNA(recipe) {
  if (!recipe) {
    return {
      dimensions: FLAVOR_DIMENSIONS.map((d) => ({ ...d, value: 0, active: false })),
      dominant: [],
      confidence: "minimal",
      isEstimated: true,
    };
  }

  const scores = {
    sweetness: 0,
    spiciness: 0,
    savory: 0,
    creaminess: 0,
    freshness: 0,
  };

  const hasIngredients = Array.isArray(recipe.ingredients) && recipe.ingredients.length > 0;

  // 1. Score from actual ingredients & quantities when available
  if (hasIngredients) {
    for (const ing of recipe.ingredients) {
      const text = `${ing.canonical_name_en || ""} ${ing.original_name || ""} ${
        ing.canonical_name_ar || ""
      } ${ing.ingredient_category || ""} ${ing.preparation_note || ""}`.toLowerCase();
      const weight = normalizeUnitWeight(ing.quantity, ing.unit);

      for (const dim of Object.keys(RULES)) {
        for (const [regex, pts] of RULES[dim]) {
          if (regex.test(text)) {
            scores[dim] += pts * weight;
          }
        }
      }
    }
  }

  // 2. Score from recipe metadata (name, category, cuisine, description)
  const metaText = `${recipe.recipe_name_en || recipe.en || ""} ${
    recipe.recipe_name_ar || recipe.ar || ""
  } ${recipe.category || recipe.cat || ""} ${recipe.cuisine || ""} ${
    recipe.description || ""
  } ${recipe.description_ar || ""}`.toLowerCase();

  const metaWeight = hasIngredients ? 0.65 : 1.15;
  for (const dim of Object.keys(RULES)) {
    for (const [regex, pts] of RULES[dim]) {
      if (regex.test(metaText)) {
        scores[dim] += pts * metaWeight;
      }
    }
  }

  const dimensions = FLAVOR_DIMENSIONS.map((d) => {
    const raw = Math.round(scores[d.key]);
    const capped = raw === 0 ? 0 : Math.min(96, Math.max(18, raw));
    return {
      ...d,
      value: capped,
      active: capped > 0,
    };
  });

  const activeSorted = [...dimensions]
    .filter((d) => d.active)
    .sort((a, b) => b.value - a.value);

  return {
    dimensions,
    dominant: activeSorted.slice(0, 2),
    confidence: hasIngredients ? "ingredients" : metaText.trim().length > 8 ? "metadata" : "minimal",
    isEstimated: true,
  };
}

export function getFlavorSummaryLabel(dna, lang = "en") {
  if (!dna || !dna.dominant || dna.dominant.length === 0) {
    return lang === "ar" ? "نكهة متوازنة" : "Balanced culinary profile";
  }
  if (dna.dominant.length === 1) {
    return lang === "ar" ? dna.dominant[0].ar : dna.dominant[0].en;
  }
  const [a, b] = dna.dominant;
  return lang === "ar" ? `${a.ar} و${b.ar}` : `${a.en} & ${b.en}`;
}

export function findSimilarFlavorRecipes(targetRecipe, allRecipes = [], limit = 4) {
  if (!targetRecipe || !Array.isArray(allRecipes) || allRecipes.length === 0) return [];
  const targetId = targetRecipe.recipe_id || targetRecipe.id;
  const targetCuisine = (targetRecipe.cuisine || "").toLowerCase();
  const targetDna = computeFlavorDNA(targetRecipe);
  const targetVec = targetDna.dimensions.map((d) => d.value);
  const targetNorm = Math.sqrt(targetVec.reduce((acc, v) => acc + v * v, 0));

  if (targetNorm === 0) return [];

  const seen = new Set([targetId]);
  const scored = [];

  for (const cand of allRecipes) {
    const cid = cand.recipe_id || cand.id;
    if (!cid || seen.has(cid)) continue;
    seen.add(cid);

    const candDna = computeFlavorDNA(cand);
    const candVec = candDna.dimensions.map((d) => d.value);
    const candNorm = Math.sqrt(candVec.reduce((acc, v) => acc + v * v, 0));
    if (candNorm === 0) continue;

    let dot = 0;
    const sharedDims = [];
    for (let i = 0; i < targetVec.length; i++) {
      dot += targetVec[i] * candVec[i];
      if (targetVec[i] > 0 && candVec[i] > 0) {
        sharedDims.push({
          ...FLAVOR_DIMENSIONS[i],
          overlap: Math.min(targetVec[i], candVec[i]),
        });
      }
    }

    const cosine = dot / (targetNorm * candNorm);
    if (cosine < 0.45) continue;

    sharedDims.sort((a, b) => b.overlap - a.overlap);
    const crossCuisine =
      targetCuisine && (cand.cuisine || "").toLowerCase() !== targetCuisine;

    scored.push({
      recipe: cand,
      similarity: Math.round(cosine * 100),
      crossCuisine,
      sharedDims: sharedDims.slice(0, 2),
      dna: candDna,
    });
  }

  // Prioritize high similarity, with a slight tie-break boost for interesting cross-cuisine matches
  scored.sort((a, b) => {
    const scoreA = a.similarity + (a.crossCuisine ? 2 : 0);
    const scoreB = b.similarity + (b.crossCuisine ? 2 : 0);
    return scoreB - scoreA;
  });

  return scored.slice(0, limit);
}
