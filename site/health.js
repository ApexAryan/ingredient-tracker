// Turns a product's points into plain words. No page code, so it can be tested with Node.
// The grade itself is worked out in ingredient_tracker/health.py.

const SUGAR = /\b(?:(?:high|low|invert|inverted|corn|cane|brown|raw|powdered|rice|malt|malted|barley|maple|tapioca|glucose|fructose|agave|beet|coconut|date|golden|turbinado|demerara|evaporated|dried|crystalline|solid|liquid|light|dark|refiner['’]?s|refinery|organic|pure)\s+)*(?:sugars?(?! ?snap| ?free| alcohol)|syrups?(?: solids)?|honey|molasses|dextrose|fructose|glucose|sucrose|maltose|agave(?: nectar)?|cane juice|treacle|jaggery|piloncillo|(?:fruit|juice) concentrates?|juice from concentrate)\b/gi;
const SALT = /\b(?:(?:sea|kosher|iodized|himalayan|celery|garlic|onion)\s+)*salts?\b|\bmonosodium glutamate\b|\bMSG\b|\bsoy sauce\b|\b(?:di|tri)?sodium (?!benzoate|nitr|propionate|erythorbate)[a-z]+(?: [a-z]*phosphate)?/gi;
const FAT = /\b(?:(?:palm|coconut|palm kernel|palm and palm kernel|fully hydrogenated|hydrogenated|interesterified)\s+)+(?:[a-z]+\s+)?(?:oils?|fat)\b|\b(?:butter ?fat|milk ?fat|anhydrous milk fat|cocoa butter|lard|tallow|shortening|heavy cream|sour cream|cream cheese|cream|(?:beef|pork|chicken) fat|bacon|beef|pork|(?:cheddar|mozzarella|parmesan|monterey jack|american|swiss|romano|provolone) cheese|cheese|whole milk|unsalted butter|salted butter)\b|(?<!(?:peanut|almond|cashew|nut|seed|sunflower|apple|cocoa|cookie|shea) )\bbutter\b/gi;
const GRAIN = /\b(?:whole(?:[ -](?:grain|wheat|oat|rolled|corn|rye|barley|spelt|durum|millet|sorghum|white))+(?: (?:flour|oats?|wheat|corn|meal|cornmeal|pasta))*|rolled oats?|steel cut oats?|oatmeal|brown rice(?! syrup)(?: flour)?|wild rice|quinoa|buckwheat|amaranth|teff|millet|farro|bulgur|popcorn|freekeh)\b/gi;

const LIMITS = { sugar: 15, salt: 20, calories: 10, saturated_fat: 10, sweetener: 4, additives: 4, fiber: 5, protein: 7, produce: 5, whole_grain: 3 };
const DRINK_LIMITS = { sugar: 10, produce: 6 };

export const g = x => `${x >= 10 ? Math.round(x) : Math.round(x * 10) / 10} g`;
const mg = x => `${Math.round(x).toLocaleString("en-US")} mg`;
export const unit = item => item.kind === "drink" || item.serving?.[1] === "ml" ? "100 ml" : "100 g";

/** The nutrition facts by name, per 100 g or 100 ml. */
export const facts = (item, settings) => item.facts && Object.fromEntries(settings.facts.map((k, i) => [k, item.facts[i]]));
export const points = (item, settings) => item.points && Object.fromEntries(settings.points.map((k, i) => [k, item.points[i]]));

const strength = share => share >= 0.6 ? "Very high" : share >= 0.3 ? "High" : "Some";

/**
 * Why a product got its grade: { against, for }, each a list of { key, points, title, text }, largest first.
 */
export function explain(item, settings) {
  const p = points(item, settings), f = facts(item, settings);
  if (!p || !f) return { against: [], for: [] };
  const per = unit(item), fat = item.kind === "fat";
  const share = k => Math.abs(p[k]) / ((item.kind === "drink" && DRINK_LIMITS[k]) || LIMITS[k]);
  const level = (k, what) => share(k) >= 0.3 ? `${strength(share(k))} in ${what}` : `Some ${what}`;
  const added = f.added_sugar !== null && f.added_sugar !== undefined && f.sugar - f.added_sugar > 0.5 ? `, ${g(f.added_sugar)} of it added` : "";
  const names = (item.additives ?? []).map(i => settings.additives[i].name).filter(x => !(item.kind === "drink" && x === "low-calorie sweetener"));
  const say = {
    sugar: () => [level("sugar", "sugar"), `${g(f.sugar)} per ${per}${added}.`],
    salt: () => [level("salt", "sodium"), `${mg(f.sodium_mg)} per ${per}. The limit for most adults is 2,300 mg a day.`],
    saturated_fat: () => fat
      ? [level("saturated_fat", "saturated fat"), `${Math.round(100 * f.saturated_fat / (f.fat || 1))}% of its fat is saturated.`]
      : [level("saturated_fat", "saturated fat"), `${g(f.saturated_fat)} per ${per}.`],
    calories: () => fat ? ["Calories from saturated fat", `${Math.round(f.saturated_fat * 9)} per ${per}.`]
      : [level("calories", "calories"), `${Math.round(f.kcal)} per ${per}.`],
    sweetener: () => ["Low-calorie sweetener", "The drink formula counts these against a drink."],
    additives: () => [names.length > 1 ? "Additives" : "An additive", `The label lists: ${names.join(", ")}.`],
    fiber: () => ["Fiber", `${g(f.fiber)} per ${per}.`],
    protein: () => ["Protein", `${g(f.protein)} per ${per}.`],
    produce: () => ["Fruit, vegetables or beans", `About ${Math.round(item.produce)}%, estimated from the order of the ingredients.`],
    whole_grain: () => ["Whole grains", "Estimated from the order of the ingredients."],
  };
  const all = Object.keys(p).filter(k => Math.abs(p[k] ?? 0) >= 0.1).map(k => ({ key: k, points: p[k], title: say[k]()[0], text: say[k]()[1] }))
    .sort((a, b) => Math.abs(b.points) - Math.abs(a.points));
  return { against: all.filter(x => x.points > 0), for: all.filter(x => x.points < 0) };
}

/** One sentence that sums up the grade. */
export function summary(item, settings) {
  const { against, for: good } = explain(item, settings), low = s => s.charAt(0).toLowerCase() + s.slice(1);
  const top = against.filter(x => x.points >= 1).slice(0, 2).map(x => low(x.title)), help = good.filter(x => x.points <= -1).slice(0, 2).map(x => low(x.title));
  if (!top.length && !help.length) return "Little in it counts for or against it.";
  if (!top.length) return `Helped by its ${help.join(" and ")}.`;
  const sentence = top.join(" and ");
  return `${sentence.charAt(0).toUpperCase() + sentence.slice(1)}${help.length ? `, partly made up for by its ${help.join(" and ")}` : ""}.`;
}

/**
 * Split a label into { text, type } pieces. type is sugar, salt, fat, additive or grain for the ingredients behind
 * the grade, and missing for the rest. Only what counted for this product is marked.
 */
export function highlight(item, settings) {
  const label = item.label ?? "", p = points(item, settings) ?? {}, counts = k => Math.abs(p[k] ?? 0) >= 0.1;
  const type = new Array(label.length).fill("");
  const mark = (pattern, name) => {
    for (const m of label.matchAll(pattern)) for (let i = m.index; i < m.index + m[0].length; i++) type[i] ||= name;
  };
  if (counts("additives") || counts("sweetener")) for (const i of item.additives ?? []) mark(new RegExp(settings.additives[i].pattern, "gi"), "additive");
  if (counts("salt")) mark(SALT, "salt");
  if (counts("sugar")) mark(SUGAR, "sugar");
  if (counts("saturated_fat")) mark(FAT, "fat");
  if (counts("whole_grain")) mark(GRAIN, "grain");
  const out = [];
  for (let i = 0; i < label.length; i++) {
    if (out.length && out.at(-1).type === (type[i] || undefined)) out.at(-1).text += label[i];
    else out.push({ text: label[i], type: type[i] || undefined });
  }
  return out;
}

const COMPARED = [["sugar", "sugar", 1, -1, g], ["sodium_mg", "sodium", 40, -1, mg], ["saturated_fat", "saturated fat", 0.5, -1, g],
  ["fiber", "fiber", 1, 1, g], ["protein", "protein", 2, 1, g]];

/** What a swap does better and worse than the original, per 100 g or 100 ml. */
export function compare(item, swap, settings) {
  const a = facts(item, settings), b = facts(swap, settings), better = [], worse = [];
  for (const [key, name, enough, good, show] of COMPARED) {
    const change = (b[key] ?? NaN) - (a[key] ?? NaN);
    if (!(Math.abs(change) >= (item.kind === "drink" && key === "sugar" ? 0.5 : enough))) continue;
    (Math.sign(change) === good ? better : worse).push(`${show(Math.abs(change))} ${change < 0 ? "less" : "more"} ${name}`);
  }
  const had = new Set(item.additives), has = new Set(swap.additives), name = i => settings.additives[i].name;
  for (const i of had) if (!has.has(i)) better.push(`no ${name(i)}`);
  for (const i of has) if (!had.has(i)) worse.push(`lists ${/^[aeiou]/.test(name(i)) ? "an" : "a"} ${name(i)}`);
  return { better, worse };
}

export const matchWord = closeness => closeness >= 65 ? "Close match" : closeness >= 40 ? "Fair match" : "Loose match";
