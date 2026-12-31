// Checks an ingredient list against dietary needs. No page code, so it can be tested with Node.
// The answer is never "safe": labels can be old, cut off or wrong.

const any = (...words) => new RegExp(`\\b(?:${words.join("|")})\\b`, "i");

const PLANTS = "coconut|almond|soy|soya|oat|rice|cashew|hemp|pea|macadamia|walnut|pistachio|hazelnut|peanut|nut|flax|sunflower|sesame|plant|plant[- ]based|vegan|dairy[- ]free|non[- ]?dairy";
const LAND_MEAT = "beef|pork|ham|bacon|veal|lamb|mutton|goat meat|bison|venison|elk|rabbit|chicken|turkey|duck|goose|poultry|sausage|salami|pepperoni|prosciutto|pancetta|chorizo|bologna|pastrami|liver|meat|meatballs?";
const FISH = "fish|salmon|tuna|cod|anchov(?:y|ies)|tilapia|pollock|haddock|halibut|sardines?|mackerel|trout|catfish|swordfish|sea bass|snapper|mahi|herring|surimi|caviar|roe|flounder|sole fillets?";
const SHELLFISH = "shrimps?|prawns?|crabs?|crabmeat|lobsters?|crayfish|crawfish|krill|langoustines?|clams?|oysters?|mussels?|scallops?|squid|calamari|octopus";

// Words that look like something they are not. They are taken out before looking.
const NOT_MILK = new RegExp(`\\b(?:${PLANTS})[- ]?(?:milk|cream|creamer|butter|yogurt|cheese)\\b|\\b(?:soymilk|almondmilk|oatmilk|coconutmilk|cashewmilk)\\b`
  + "|\\b(?:cocoa|shea|apple|pumpkin|cookie|mango|seed|kokum) butter\\b|\\bbutter (?:beans?|lettuce)\\b|\\bcream of (?:tartar|wheat|rice|coconut)\\b|\\bcream(?:ed)? corn\\b|\\bmilk thistle\\b|\\bnon[- ]?dairy\\b|\\bcream soda\\b|\\bbread (?:&|and|'?n'?) ?butters?\\b", "gi");
/** Whether a name, category or label mentions meat, poultry or eggs, whose recalls USDA handles. */
export const usdaFood = text => new RegExp(`\\b(?:${LAND_MEAT}|eggs?)\\b`, "i").test(text.replace(NOT_MEAT, " "));
const NOT_MEAT = new RegExp(`\\b(?:vegan|vegetarian|veggie|meatless|plant[- ]based|imitation|meat[- ]free)\\s+(?:\\w+\\s+)?(?:${LAND_MEAT}|${FISH})\\b|\\bcoconut meat\\b|\\bduck sauce\\b|\\bturkey red\\b|\\bmeat (?:substitute|alternative|analogue)\\b`
  + "|\\boyster (?:mushrooms?|crackers?)\\b|\\bcrab ?apples?\\b", "gi");
const NOT_FLOUR = /\b(?:rice|corn|maize|almond|oat|coconut|tapioca|cassava|potato|chick ?pea|garbanzo|garbanzo bean|bean|lentil|pea|sorghum|millet|soy|soya|buckwheat|quinoa|teff|amaranth|banana|plantain|arrowroot|peanut|nut|flax(?:seed)?|chestnut|masa|yam|green lentil|navy bean|fava bean)s? flours?\b/gi;
const NOT_ALCOHOL = /\bsugar alcohols?\b|\b(?:red |white |rice |distilled )*(?:wine|champagne|sherry|beer|malt) vinegars?\b|\b(?:root|ginger|birch) beers?\b|\bginger ale\b|\b(?:rum|bourbon|whiskey|brandy|wine|beer|tequila) flavou?r(?:ing|ed)?s?\b|\bbourbon vanilla\b|\bwine grapes?\b|\bnon[- ]?alcoholic\b|\balcohol[- ]free\b/gi;
// "Free of milk" and "contains no eggs" are not milk and eggs.
const DENIED = /\b(?:free (?:of|from)|contains? no|no added|without|does not contain)\b[^.;:,(]*|\b[\w]+[- ]free\b/gi;
const TRACES = /\b(?:may (?:also )?contain|(?:made|produced|manufactured|processed|packaged|packed) (?:in|on) [^.,(]*(?:facility|equipment|plant|line)|shared (?:equipment|facility))\b[^.]*/gi;

const MILK = any("milk", "milkfat", "buttermilk", "cream", "creme", "butter", "butterfat", "butteroil", "cheeses?", "whey", "casein", "caseinates?", "lactose", "lactalbumin", "yogh?urt", "ghee", "curds?", "custard",
  "kefir", "dairy", "cheddar", "mozzarella", "parmesan", "romano", "ricotta", "feta", "queso", "quark", "dulce de leche");
const EGG = any("eggs?", "egg whites?", "egg yolks?", "albumen", "ovalbumin", "mayonnaise", "meringue");
const WHEAT = any("wheat", "whole ?wheat", "semolina", "durum", "spelt", "farro", "kamut", "einkorn", "bulg[ua]r", "couscous", "seitan", "farina", "graham", "triticale", "panko",
  "(?:enriched|bleached|unbleached|all[- ]purpose|white|bread|cake|pastry) flour");
const MAYBE_WHEAT = any("flour", "bread ?crumbs?", "noodles?", "pasta", "macaroni", "spaghetti");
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
  milk: { label: "Milk", allergen: true, ignore: [NOT_MILK, /\bbutter flavou?r(?:ing)?\b/gi], no: MILK, maybe: any("chocolate(?! liquor)", "margarine", "creamer") },
  egg: { label: "Eggs", allergen: true, ignore: [/\b(?:vegan|eggless) mayonnaise\b/gi], no: EGG },
  fish: { label: "Fish", allergen: true, ignore: [NOT_MEAT], no: any(FISH), maybe: any("worcestershire(?: sauce)?") },
  shellfish: { label: "Shellfish", allergen: true, ignore: [NOT_MEAT], no: any(SHELLFISH) },
  treenut: { label: "Tree nuts", allergen: true, ignore: [/\bwater chestnuts?\b/gi], no: any("almonds?", "almondmilk", "cashews?", "walnuts?", "pecans?", "pistachios?", "hazelnuts?", "filberts?", "macadamias?", "brazil nuts?", "pine ?nuts?", "pralines?", "marzipan", "gianduja", "tree nuts?", "mixed nuts", "chestnuts?"),
    maybe: any("nuts?", "nougat", "nut butter") },
  peanut: { label: "Peanuts", allergen: true, no: any("peanuts?", "groundnuts?"), maybe: any("mixed nuts", "nuts") },
  wheat: { label: "Wheat", allergen: true, ignore: [NOT_FLOUR], no: WHEAT, maybe: MAYBE_WHEAT },
  soy: { label: "Soy", allergen: true, ignore: [/\bsoy(?:a|bean|beans)? oils?\b/gi], ignored: /\bsoy(?:a|bean|beans)? oils?\b/i, no: any("soy", "soya", "soybeans?", "soymilk", "tofu", "tempeh", "edamame", "miso", "tamari", "natto"), maybe: any("textured vegetable protein", "hydrolyzed vegetable protein") },
  sesame: { label: "Sesame", allergen: true, no: any("sesame", "tahini", "benne", "halvah") },
  sodium: { label: "Lower sodium", limit: "sodium_mg", high: 460, what: "sodium", show: x => `${Math.round(x)} mg` },
  sugar: { label: "Lower added sugar", limit: "added_sugar", high: 10, what: "added sugar", show: x => `${Math.round(x)} g` },
};

export const DIETS = ["vegetarian", "vegan", "gluten", "pork", "alcohol", "halal", "kosher", "sodium", "sugar"];
export const ALLERGENS = ["milk", "egg", "fish", "shellfish", "treenut", "peanut", "wheat", "soy", "sesame"];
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
  if (rule.ignored?.test(text)) return { need, status: "unclear", why: rule.ignored.exec(text)[0].toLowerCase() };
  const trace = traces && look(rule.no, traces);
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
