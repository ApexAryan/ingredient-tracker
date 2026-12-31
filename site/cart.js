// Grocery cart calculations. No page code, so it can be tested with Node.
import { addedSugar } from "./diet.js";

export const NUTRIENTS = {
  kcal: { name: "Calories", unit: "", low: "calories", high: "calories" }, protein: { name: "Protein", unit: "g" }, carbs: { name: "Carbohydrates", unit: "g" }, fat: { name: "Fat", unit: "g" },
  fiber: { name: "Fiber", unit: "g" }, saturated_fat: { name: "Saturated fat", unit: "g" }, added_sugar: { name: "Added sugar", unit: "g" }, sodium_mg: { name: "Sodium", unit: "mg" },
};
const KEYS = Object.keys(NUTRIENTS);
export const ACTIVITY = { low: ["Mostly sitting", 1.2], light: ["Light exercise 1 to 3 days a week", 1.375], medium: ["Exercise 3 to 5 days a week", 1.55], high: ["Hard exercise 6 or 7 days a week", 1.725] };

/**
 * What one person needs in a day, as { min, max } for each nutrient.
 * Calories: Mifflin-St Jeor formula. Protein, saturated fat and sodium: Dietary Guidelines for Americans, 2025-2030.
 * Fiber (14 g per 1,000 calories), carbohydrates (45-65% of calories) and fat (20-35%): National Academies.
 * Added sugar: 10% of calories, which is how FDA sets the 50 g on labels.
 */
export function daily(profile) {
  const { age, sex, kg, cm, activity, pregnant } = profile;
  const general = !(age >= 18) || !kg || !cm || Boolean(pregnant);
  let kcal = 2000, protein = 50; // what US labels assume
  if (!general) {
    const rest = 10 * kg + 6.25 * cm - 5 * age + ({ male: 5, female: -161 }[sex] ?? -78); // between the two when not given
    kcal = Math.round(rest * (ACTIVITY[activity] ?? ACTIVITY.low)[1] / 10) * 10;
    protein = 1.2 * kg;
  }
  return { general, needs: {
    kcal: { min: 0.9 * kcal, max: 1.1 * kcal, aim: kcal }, protein: { min: protein }, carbs: { min: 0.45 * kcal / 4, max: 0.65 * kcal / 4 },
    fat: { min: 0.2 * kcal / 9, max: 0.35 * kcal / 9 }, fiber: { min: 14 * kcal / 1000 }, saturated_fat: { max: 0.1 * kcal / 9 },
    added_sugar: { max: 0.1 * kcal / 4 }, sodium_mg: { max: 2300 },
  } };
}

/** The same, for everyone over the whole period. */
export function targets(profile) {
  const { general, needs } = daily(profile), times = (profile.people || 1) * (profile.days || 7);
  return { general, times, needs: Object.fromEntries(Object.entries(needs).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).map(([s, x]) => [s, x * times]))])) };
}

/** Grams or ml of an entry that will be eaten in this period, or null when the package size is unknown. */
export const amount = entry => entry.size ? entry.size * entry.count * (entry.used ?? 1) : null;

/** entry: { size, count, used, facts per 100, label }. Returns null when it cannot be counted. */
export function nutrition(entry) {
  const grams = amount(entry);
  if (grams === null || !entry.facts) return null;
  return Object.fromEntries(KEYS.map(k => [k, (k === "added_sugar" ? addedSugar(entry.facts, entry.label) : entry.facts[k] ?? 0) * grams / 100]));
}
const add = (a, b) => Object.fromEntries(KEYS.map(k => [k, a[k] + (b?.[k] ?? 0)]));
export const totals = entries => entries.map(nutrition).reduce(add, Object.fromEntries(KEYS.map(k => [k, 0])));

/**
 * How each nutrient is doing: low, ok, high, or pace. "pace" means it is within the limit only because the cart does
 * not cover the whole period yet: filling it with more of the same would go over.
 */
export function assess(have, { needs }) {
  const covered = Math.min(1, have.kcal / needs.kcal.aim) || 0;
  return KEYS.map(key => {
    const { min, max } = needs[key], value = have[key];
    const state = max && value > max ? "high" : max && key !== "kcal" && covered >= 0.2 && value / covered > max * 1.05 ? "pace" : min && value < min ? "low" : "ok";
    return { key, have: value, min, max, state, share: value / (min ?? max) };
  });
}

const WEIGHT = { kcal: 1, protein: 2, carbs: 1, fat: 0.5, fiber: 1.5, saturated_fat: 1, added_sugar: 1, sodium_mg: 1 };
/** How far a cart is from the targets. 0 is on target. */
export function distance(have, { needs }) {
  return KEYS.reduce((sum, k) => {
    const { min, max } = needs[k], short = min ? Math.max(0, 1 - have[k] / min) : 0, over = max ? Math.max(0, have[k] / max - 1) : 0;
    return sum + WEIGHT[k] * (short ** 2 + over ** 2);
  }, 0);
}

/**
 * Foods that close the largest gaps without pushing something else too high.
 * foods: { name, facts, grams, package, daily, label }, already filtered for the person's diet.
 * Returns up to `gaps` of { key, short, foods: [{ food, packs, used, adds }] }.
 */
export function suggest(have, target, foods, gaps = 2) {
  const covered = Math.min(1, have.kcal / target.needs.kcal.aim) || 0, now = distance(have, target);
  const lacking = ["protein", "fiber", "fat", "carbs", "kcal"].map(key => ({ key, short: target.needs[key].min - have[key], ratio: have[key] / target.needs[key].min }))
    .filter(x => x.short > 0 && x.ratio < 0.97)
    .sort((a, b) => (["protein", "fiber"].includes(b.key) - ["protein", "fiber"].includes(a.key)) || a.ratio - b.ratio);
  // Worth suggesting only when it is richer in what is missing than the diet as a whole needs to be.
  const rich = (gives, key) => ["fat", "carbs", "kcal"].includes(key) || gives[key] / gives.kcal >= target.needs[key].min / target.needs.kcal.aim;
  // Never past a limit, and next to nothing of what is already too high.
  const over = gives => KEYS.some(k => { const { max } = target.needs[k]; return max && have[k] + gives[k] > Math.max(max, have[k] + (k === "kcal" ? gives[k] : 0.05 * max)); });
  // With enough calories already, only protein and fiber are worth adding.
  const chosen = lacking.filter(x => covered < 0.9 || ["protein", "fiber"].includes(x.key)).slice(0, gaps);
  return chosen.map(({ key, short }) => ({ key, short, foods: foods.flatMap(food => {
    const most = food.daily * target.times;
    return [most / 2, most].map(grams => {
      const packs = Math.ceil(grams / food.grams - 1e-9), used = grams / (packs * food.grams);
      const gives = nutrition({ size: food.grams, count: packs, used, facts: food.facts, label: food.label });
      return { food, packs, used, adds: gives[key], gain: rich(gives, key) && !over(gives) ? now - distance(add(have, gives), target) : 0 };
    }).filter(x => x.gain > 0 && x.adds >= 0.1 * short).sort((a, b) => b.gain - a.gain).slice(0, 1);
  }).sort((a, b) => b.gain * Math.min(1, b.adds / short) - a.gain * Math.min(1, a.adds / short)).slice(0, 3) })).filter(x => x.foods.length);
}

/** The items that bring most of a nutrient, largest first: { entry, value, share }. */
export function sources(entries, key) {
  const all = entries.map(entry => ({ entry, value: nutrition(entry)?.[key] ?? 0 })), total = all.reduce((s, x) => s + x.value, 0) || 1;
  return all.filter(x => x.value > 0).map(x => ({ ...x, share: x.value / total })).sort((a, b) => b.value - a.value);
}
