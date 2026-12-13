/**
 * frontend/src/services/api.js
 * ============================
 * Centralized API service for communicating with SILLA FastAPI backend.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  const config = {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  };

  try {
    const res = await fetch(url, config);
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(errBody.detail || `Request failed with status ${res.status}`);
    }
    return await res.json();
  } catch (err) {
    console.error(`API Error on [${options.method || "GET"} ${endpoint}]:`, err);
    throw err;
  }
}

export const api = {
  // System Health
  getHealth: () => request("/health"),

  // Recipes
  getRecipes: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.append("search", params.search);
    if (params.category && params.category !== "all") qs.append("category", params.category);
    if (params.cuisine && params.cuisine !== "all") qs.append("cuisine", params.cuisine);
    if (params.limit) qs.append("limit", params.limit);
    if (params.offset) qs.append("offset", params.offset);
    const query = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/recipes${query}`);
  },

  getRecipe: (recipeId) => request(`/recipes/${encodeURIComponent(recipeId)}`),

  // NLP Semantic Search
  search: (query, topK = 6) =>
    request("/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k: topK }),
    }),

  // Catalog Lookups (Ingredients)
  getIngredients: () => request("/ingredients"),

  // SILLA AI RAG Assistant
  chatAssistant: ({ message, servings = null, budgetEgp = null, pantry = [] }) =>
    request("/assistant/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        servings,
        budget_egp: budgetEgp,
        pantry,
      }),
    }),

  // Pantry Recipe Suggestions
  getPantrySuggestions: ({ pantryItems = [], expiringItems = [], topK = 8 }) =>
    request("/recipes/pantry-suggestions", {
      method: "POST",
      body: JSON.stringify({
        pantry_items: pantryItems,
        expiring_items: expiringItems,
        top_k: topK,
      }),
    }),

  // Smart Meal Planner
  generateMealPlan: ({ days = 3, servings = 4, budgetEgp = null, diet = "all", mealType = "main", pantryItems = [], maxTimeMin = null }) =>
    request("/meal-planner/generate", {
      method: "POST",
      body: JSON.stringify({
        days,
        servings,
        budget_egp: budgetEgp,
        diet,
        meal_type: mealType,
        pantry_items: pantryItems,
        max_time_min: maxTimeMin,
      }),
    }),

  replaceMeal: ({ currentRecipeIds, replaceRecipeId, servings = 4, diet = "all", mealType = "main" }) =>
    request("/meal-planner/replace-meal", {
      method: "POST",
      body: JSON.stringify({
        current_recipe_ids: currentRecipeIds,
        replace_recipe_id: replaceRecipeId,
        servings,
        diet,
        meal_type: mealType,
      }),
    }),

  // Smart Meal Organizer (Replaces Price Comparison)
  discoverFromPantry: ({ pantryItems = [], householdSize = 4, diet = "all", maxTimeMin = null, topK = 12 }) =>
    request("/meal-organizer/discover", {
      method: "POST",
      body: JSON.stringify({
        pantry_items: pantryItems,
        household_size: householdSize,
        diet,
        max_time_min: maxTimeMin,
        top_k: topK,
      }),
    }),

  generateWeeklySchedule: ({
    pantryItems = [],
    days = 7,
    householdSize = 4,
    diet = "all",
    maxTimeMin = null,
    allowMultiDay = true,
    seedOffset = 0,
    excludeRecipeIds = [],
  }) =>
    request("/meal-organizer/weekly-schedule", {
      method: "POST",
      body: JSON.stringify({
        pantry_items: pantryItems,
        days,
        household_size: householdSize,
        diet,
        max_time_min: maxTimeMin,
        allow_multi_day: allowMultiDay,
        seed_offset: seedOffset,
        exclude_recipe_ids: excludeRecipeIds,
      }),
    }),

  consumeMealFromPantry: ({ recipeId, portionsCooked = 4, pantryItems = [] }) =>
    request("/meal-organizer/consume", {
      method: "POST",
      body: JSON.stringify({
        recipe_id: recipeId,
        portions_cooked: portionsCooked,
        pantry_items: pantryItems,
      }),
    }),

  // Recipe Remix & Ingredient Customizer
  remixSuggest: ({ baseRecipeId, addedIngredientIds = [], removedIngredientIds = [], servings = 4, topK = 8 }) =>
    request("/recipes/remix-suggest", {
      method: "POST",
      body: JSON.stringify({
        base_recipe_id: baseRecipeId,
        added_ingredient_ids: addedIngredientIds,
        removed_ingredient_ids: removedIngredientIds,
        servings,
        top_k: topK,
      }),
    }),

  // Smart Kitchen & Prep Hub
  searchCanonicalIngredients: ({ q = "", limit = 25 } = {}) => {
    const qs = new URLSearchParams();
    if (q) qs.append("q", q);
    if (limit) qs.append("limit", limit);
    return request(`/kitchen-hub/ingredients?${qs.toString()}`);
  },

  buildKitchenPlan: ({ recipeIds = [], servings = {}, userPantry = {}, substituted = {} }) =>
    request("/kitchen-hub/plan", {
      method: "POST",
      body: JSON.stringify({
        recipe_ids: recipeIds,
        servings,
        user_pantry: userPantry,
        substituted,
      }),
    }),
};

export default api;
