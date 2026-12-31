// Checks an ingredient list against dietary needs. No page code, so it can be tested with Node.
// The answer is never "safe": labels can be old, cut off or wrong.

import RULES from "./allergens.js";

const any = (...words) => new RegExp(`\\b(?:${words.join("|")})\\b`, "i");

const LAND_MEAT = "beef|pork|ham|bacon|veal|lamb|mutton|goat meat|bison|venison|elk|rabbit|chicken|turkey|duck|goose|poultry|sausage|salami|pepperoni|prosciutto|pancetta|chorizo|bologna|pastrami|liver|meat|meatballs?";
const FISH = "fish|bonito|katsuobushi|eel|perch|whiting|swai|basa|salmon|tuna|cod|anchov(?:y|ies)|tilapia|pollock|haddock|halibut|sardines?|mackerel|trout|catfish|swordfish|sea bass|snapper|mahi|herring|surimi|caviar|roe|flounder|sole fillets?";
const SHELLFISH = "shrimps?|prawns?|crabs?|crabmeat|lobsters?|crayfish|crawfish|krill|langoustines?|clams?|oysters?|mussels?|scallops?|squid|calamari|cuttlefish|cephalopods?|octopus";

// Words that look like something they are not. They are taken out before looking. The allergen words are shared with Python.
const every = pattern => new RegExp(pattern, "gi"), one = pattern => pattern && new RegExp(pattern, "i");
const NOT_MILK = every(RULES.alike.milk), NOT_MEAT = every(RULES.alike.meat), NOT_FLOUR = every(RULES.alike.flour);
/** Whether a name, category or label mentions meat, poultry or eggs, whose recalls USDA handles. */
export const usdaFood = text => new RegExp(`\\b(?:${LAND_MEAT}|eggs?)\\b`, "i").test(text.replace(NOT_MEAT, " "));
const NOT_ALCOHOL = /\bsugar alcohols?\b|\b(?:red |white |rice |distilled )*(?:wine|champagne|sherry|beer|malt) vinegars?\b|\b(?:root|ginger|birch) beers?\b|\bginger ale\b|\b(?:rum|bourbon|whiskey|brandy|wine|beer|tequila) flavou?r(?:ing|ed)?s?\b|\bbourbon vanilla\b|\bwine grapes?\b|\bnon[- ]?alcoholic\b|\balcohol[- ]free\b/gi;
// "Free of milk" and "contains no eggs" are not milk and eggs.
const DENIED = every(RULES.denied), TRACES = every(RULES.traces);

const { milk: { no: MILK_WORDS }, egg: { no: EGG_WORDS }, wheat: { no: WHEAT_WORDS, maybe: FLOUR_WORDS } } = RULES.allergens;
const MILK = one(MILK_WORDS), EGG = one(EGG_WORDS), WHEAT = one(WHEAT_WORDS), MAYBE_WHEAT = one(FLOUR_WORDS);
const GELATIN = /\bgelatine?\b/i;

// no: rules it out. maybe: could go either way. ignore: look-alikes to take out first.
const NEEDS = {
  vegetarian: { label: "Vegetarian", ignore: [NOT_MEAT, /\b(?:vegetable|vegan) gelatine?\b/gi, /\b(?:vegetable|microbial|vegetarian|non[- ]animal) (?:rennet|enzymes?)\b/gi],
    no: any(LAND_MEAT, FISH, SHELLFISH, "gelatine?", "lard", "tallow", "suet", "animal (?:fat|shortening)", "carmine", "cochineal", "isinglass", "collagen", "bone broth"),
    maybe: any("rennet", "enzymes?", "worcestershire(?: sauce)?", "l-?cysteine") },
  vegan: { label: "Vegan", ignore: [NOT_MEAT, NOT_MILK, /\b(?:vegetable|vegan) gelatine?\b/gi, /\b(?:vegetable|microbial|vegetarian|non[- ]animal) (?:rennet|enzymes?)\b/gi],
    no: new RegExp([any(LAND_MEAT, FISH, SHELLFISH, "gelatine?", "lard", "tallow", "suet", "animal (?:fat|shortening)", "carmine", "cochineal", "isinglass", "collagen", "bone broth",
      "honey", "beeswax", "shellac", "confectioner'?s'? glaze", "royal jelly", "lanolin"), MILK, EGG].map(r => r.source).join("|"), "i"),
    maybe: any("rennet", "worcestershire(?: sauce)?", "l-?cysteine", "mono[- ]?(?:and|&) ?di-?glycerides", "monoglycerides", "vitamin d-?3", "stearic acid", "glycerin") },
  gluten: { label: "Gluten-free", ignore: [NOT_FLOUR, /\bcorn gluten\b|\bgluten[- ]free (?:\w+ )?oats?\b/gi], no: new RegExp([WHEAT, any("barley", "rye", "malt", "malted", "brewer'?s yeast", "gluten")].map(r => r.source).join("|"), "i"),
    maybe: new RegExp([MAYBE_WHEAT, any("oats?", "oatmeal", "soy sauce")].map(r => r.source).join("|"), "i") },
  pork: { label: "No pork", ignore: [NOT_MEAT, /\b(?:turkey|beef|chicken|duck)\s+(?:\w+\s+)?(?:ham|bacon|sausage|pepperoni|salami|chorizo)\b/gi, /\b(?:beef|fish|kosher|halal|vegetable|vegan) gelatine?\b/gi],
    no: any("pork", "ham", "bacon", "lard", "prosciutto", "pancetta"), maybe: any("gelatine?", "sausage", "pepperoni", "salami", "chorizo", "bologna", "animal (?:fat|shortening)") },
  alcohol: { label: "No alcohol", ignore: [NOT_ALCOHOL], no: any("alcohol", "ethanol", "wine", "beer", "rum", "bourbon", "whiske?y", "brandy", "vodka", "tequila", "liqueur", "cognac", "sherry", "marsala", "sake", "mirin", "champagne"),
    maybe: any("vanilla extract") },
  halal: { label: "Halal", certify: true, ignore: [NOT_MEAT, NOT_ALCOHOL, /\bhalal\s+(?:\w+\s+)?\w+/gi, /\b(?:turkey|beef|chicken) (?:ham|bacon|sausage|pepperoni|salami)\b/gi],
    no: any("pork", "ham", "bacon", "lard", "prosciutto", "pancetta", "alcohol", "wine", "beer", "rum", "bourbon", "whiske?y", "brandy", "vodka", "tequila", "liqueur", "cognac", "sherry", "marsala", "sake", "mirin"),
    maybe: any(LAND_MEAT, "gelatine?", "enzymes?", "rennet", "tallow", "animal (?:fat|shortening)", "mono[- ]?(?:and|&) ?di-?glycerides", "vanilla extract") },
  kosher: { label: "Kosher", certify: true, ignore: [NOT_MEAT, /\bkosher\s+(?:\w+\s+)?\w+/gi, /\b(?:turkey|beef|chicken) (?:ham|bacon|sausage|pepperoni|salami)\b/gi],
    no: any("pork", "ham", "bacon", "lard", "prosciutto", "pancetta", SHELLFISH, "catfish", "carmine", "cochineal"),
    maybe: any(LAND_MEAT, "gelatine?", "enzymes?", "rennet", "tallow", "wine", "grape juice", "animal (?:fat|shortening)", "cheese") },
  ...Object.fromEntries(Object.entries(RULES.allergens).map(([name, { label, no, maybe, ignore = [] }]) =>
    [name, { label, allergen: true, no: one(no), maybe: one(maybe), ignore: ignore.map(x => every(RULES.alike[x] ?? x)) }])),
  sodium: { label: "Lower sodium", limit: "sodium_mg", high: 460, what: "sodium", show: x => `${Math.round(x)} mg` },
  sugar: { label: "Lower added sugar", limit: "added_sugar", high: 10, what: "added sugar", show: x => `${Math.round(x)} g` },
};

NEEDS.soy.ignored = one(RULES.alike["soy oil"]); // refined soybean oil is only "unclear"

export const DIETS = ["vegetarian", "vegan", "gluten", "pork", "alcohol", "halal", "kosher", "sodium", "sugar"];
export const ALLERGENS = Object.keys(RULES.allergens);
export const allergenLabel = name => RULES.allergens[name].label;
export const needLabel = need => NEEDS[need].allergen ? `No ${NEEDS[need].label.toLowerCase()}` : NEEDS[need].label;

const HAS_SUGAR = /\b(?:sugar|syrup|honey|molasses|dextrose|fructose|glucose|sucrose|agave|cane juice|juice concentrate)\b/i;
/** Added sugar per 100 g. When the label does not say, all its sugar counts if a sugar is listed. That can be too high. */
export function addedSugar(facts, label) {
  if (facts.added_sugar !== null && facts.added_sugar !== undefined) return facts.added_sugar;
  return HAS_SUGAR.test(label ?? "") ? facts.sugar ?? 0 : 0;
}

function checkLimit(need, item, facts) {
  const { limit, high, what, show } = NEEDS[need];
  if (!facts) return { need, status: "unclear", why: "no nutrition facts on record" };
  const amount = limit === "added_sugar" ? addedSugar(facts, item.label) : facts[limit];
  const serving = item.serving?.[0], each = amount * (serving ?? 100) / 100;
  // FDA calls 20% or more of a day's limit in one serving "high".
  return each >= high ? { need, status: "conflict", why: `${show(each)} of ${what} per ${serving ? "serving" : "100 g"}` } : { need, status: "clear" };
}

function checkList(need, item) {
  if (/^see (?:the )?(?:package|label)/i.test(item.label ?? "")) item = { ...item, label: "" };
  const rule = NEEDS[need], from = item.label || item.name || "";
  let text = from.replace(/’/g, "'");
  const traces = (text.match(TRACES) ?? []).join(" ");
  text = text.replace(TRACES, " ").replace(DENIED, " ");
  const look = (pattern, where) => { let t = where; for (const r of rule.ignore ?? []) t = t.replace(r, " "); return pattern?.exec(t)?.[0].toLowerCase(); };
  const no = look(rule.no, text);
  if (no) {
    if (need === "vegetarian" || need === "vegan") if (GELATIN.test(no)) return { need, status: "conflict", why: "gelatin, which is made from animals" };
    return { need, status: "conflict", why: no };
  }
  if (need === "kosher" && item.label && any("beef", "chicken", "turkey", "lamb").test(text) && MILK.test(text.replace(NOT_MILK, " "))) return { need, status: "conflict", why: "meat and dairy together" };
  if (!item.label) return { need, status: "unclear", why: "no ingredient list on record" };
  const maybe = look(rule.maybe, text);
  if (maybe) return { need, status: "unclear", why: maybe };
  const oil = rule.ignored?.exec(`${text} ${traces}`);
  if (oil) return { need, status: "unclear", why: oil[0].toLowerCase() };
  const trace = traces && (look(rule.no, traces) ?? look(rule.maybe, traces));
  if (trace) return { need, status: "unclear", why: `may contain ${trace}` };
  if (need === "sesame" && item.verified < "2023-01-01" && any("spices?", "natural flavou?rs?", "natural flavou?rings?").test(text))
    return { need, status: "unclear", why: "labels did not have to name sesame before 2023, and this one lists spices or flavors" };
  // Meat is often sold with a list of only what was added to it: "CURED WITH WATER, SALT".
  const named = look(rule.no, (item.name ?? "").replace(DENIED, " "));
  if (named) return /\b(?:cured with|solution|contains up to|broth added)\b/i.test(text) ? { need, status: "conflict", why: named }
    : { need, status: "unclear", why: `the name says “${named}”, but the ingredient list does not` };
  if ((need === "wheat" || need === "gluten") && /\bbreaded\b/i.test(item.name)) return { need, status: "unclear", why: "the name says it is breaded" };
  return { need, status: "clear" };
}

/** { status, reasons } where status is the worst of all needs: conflict, unclear or clear. facts are per 100 g. */
export function check(item, needs, facts) {
  const reasons = needs.map(need => NEEDS[need].limit ? checkLimit(need, item, facts) : checkList(need, item));
  const status = ["conflict", "unclear"].find(s => reasons.some(r => r.status === s)) ?? "clear";
  return { status, reasons: reasons.filter(r => r.status !== "clear"), certify: needs.filter(k => NEEDS[k].certify) };
}
export const STATUS = { conflict: "Conflicts", unclear: "Unclear", clear: "Nothing found" };
