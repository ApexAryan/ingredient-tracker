// The health grade, highlighted label and swap on a product page.
import { checked, settings, swaps } from "./catalog.js";
import { needLabel, STATUS, usdaFood } from "./diet.js";
import { badge, h, many } from "./dom.js";
import { compare, explain, facts, highlight, matchWord, summary, unit } from "./health.js";
import { thumb } from "./photos.js";
import { recallPanel, recallStatus } from "./recalls.js";
import { needs, put } from "./store.js";

const NO_GRADE = {
  missing: "USDA’s record of this product is missing nutrition facts that the grade needs.",
  implausible: "The nutrition facts on record don’t add up, so we don’t grade it.",
  not_graded: "We don’t grade this kind of product.",
};
// What each additive is, with the page it comes from.
const FDA = "https://www.fda.gov/food/";
const NOTES = {
  "partially hydrogenated oil": ["FDA decided in 2015 that it is no longer generally recognized as safe, and January 1, 2021 was the last date to remove it from food. A label that still lists it is probably old.", `${FDA}food-additives-petitions/trans-fat`, "FDA"],
  "artificial dye": ["FDA announced in April 2025 that it plans to phase out petroleum-based dyes. It says most children have no bad reaction to color additives, but some may be sensitive to them.", `${FDA}food-additives-petitions/color-additives-questions-and-answers-consumers`, "FDA"],
  "low-calorie sweetener": ["FDA considers the ones it has approved safe in normal use. The World Health Organization advises against using them to control weight.", "https://www.who.int/news/item/15-05-2023-who-advises-not-to-use-non-sugar-sweeteners-for-weight-control-in-newly-released-guideline", "WHO"],
  "nitrite or nitrate": ["Used to cure meat. The World Health Organization’s cancer agency classes processed meat as a cause of cancer. That covers processed meat as a whole, not nitrites alone.", "https://www.who.int/news-room/questions-and-answers/item/cancer-carcinogenicity-of-the-consumption-of-red-meat-and-processed-meat", "WHO"],
  "artificial flavor": ["Flavoring that isn’t made from a natural source such as fruit, spices or meat. It counts a little here as a sign of processing, not because of a known harm.", "https://www.law.cornell.edu/cfr/text/21/101.22", "Federal labeling rule"],
  preservative: ["Keeps food from spoiling. It counts a little here as a sign of processing, not because of a known harm.", `${FDA}food-additives-and-gras-ingredients-information-consumers/types-food-ingredients`, "FDA"],
};
const LEGEND = { sugar: "Sugars", salt: "Salt and sodium", fat: "Saturated fat", additive: "Additives", grain: "Whole grains" };

/** One line that says whether a product fits the person's needs. */
export function dietLine(found, long = false) {
  if (!found) return null;
  const { status, reasons, certify } = found;
  const why = reasons.filter(r => r.status === status).map(r => `${needLabel(r.need)}: ${r.why}`);
  return h("p", { class: `diet ${status}` }, h("strong", {}, `${STATUS[status]}. `),
    why.length ? `${(long ? why : why.slice(0, 1)).join("; ")}.` : "The label shows no conflict with your needs.",
    long && why.length > 0 && status === "conflict" && reasons.some(r => r.status === "unclear") && ` Also unclear: ${reasons.filter(r => r.status === "unclear").map(r => `${needLabel(r.need)} (${r.why})`).join("; ")}.`,
    long && certify.length > 0 && " An ingredient list can’t prove a food is halal or kosher, so look for the symbol on the package.",
    long && " Labels can be old or incomplete, so read the package.");
}

export const addButton = (entry, label = "Add to cart") => h("button", { type: "button", class: "small", onclick: e => {
  put(entry); const b = e.currentTarget; b.textContent = "Added"; setTimeout(() => { b.textContent = label; }, 1200);
} }, label);

const LINES = [["kcal", "Calories", ""], ["fat", "Fat", "g"], ["saturated_fat", "Saturated fat", "g"], ["sodium_mg", "Sodium", "mg"], ["carbs", "Carbohydrates", "g"],
  ["fiber", "Fiber", "g"], ["sugar", "Sugar", "g"], ["added_sugar", "Added sugar", "g"], ["protein", "Protein", "g"]];
const amount = (x, u) => x === null || x === undefined ? "Not listed" : `${Math.round(x * 10) / 10}${u && ` ${u}`}`;
const LOW_IS_GOOD = ["saturated_fat", "sodium_mg", "sugar", "added_sugar"], HIGH_IS_GOOD = ["fiber", "protein"];

function reasons(title, list, cls) {
  return list.length > 0 && h("div", {}, h("h3", {}, title), h("ul", { class: `reasons ${cls}` }, list.map(r => h("li", {}, h("b", {}, r.title), ` ${r.text}`))));
}

export async function healthPanel(product) {
  const s = await settings(), { against, for: good } = explain(product, s), found = facts(product, s);
  if (!product.grade) return h("section", { class: "panel" }, h("h2", {}, "Health grade"), h("p", {}, `No grade. ${NO_GRADE[product.status] ?? NO_GRADE.missing}`));
  const parts = highlight(product, s), used = new Set(parts.map(p => p.type).filter(Boolean));
  const listed = (product.additives ?? []).map(i => s.additives[i].name);
  return h("section", { class: "panel" }, h("h2", {}, "Health grade"),
    h("div", { class: "verdict" }, badge(product.grade, "big"), h("p", {}, summary(product, s))),
    h("div", { class: "two" }, reasons("What counts against it", against, "bad"), reasons("What counts for it", good, "good")),
    product.label && h("div", {}, h("h3", {}, "Ingredients behind the grade"),
      used.size > 0 && h("p", { class: "legend" }, Object.entries(LEGEND).filter(([k]) => used.has(k)).map(([k, name]) => h("mark", { class: k }, name))),
      h("p", { class: "label" }, parts.map(p => p.type ? h("mark", { class: p.type }, p.text) : p.text))),
    listed.length > 0 && h("details", {}, h("summary", {}, `About the ${listed.length > 1 ? "additives" : "additive"} it lists`),
      h("dl", { class: "notes" }, listed.map(name => [h("dt", {}, name.charAt(0).toUpperCase() + name.slice(1)), h("dd", {}, NOTES[name][0], " ", h("a", { href: NOTES[name][1] }, `Source: ${NOTES[name][2]}`))]))),
    found && h("details", {}, h("summary", {}, "Nutrition facts"), h("table", { class: "plain" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Amount"), h("th", { scope: "col" }, `Per ${unit(product)}`), product.serving && h("th", { scope: "col" }, `Per serving (${product.serving[0]} ${product.serving[1]})`))),
      h("tbody", {}, LINES.map(([k, name, u]) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, amount(found[k], u)),
        product.serving && h("td", {}, found[k] === null ? "Not listed" : amount(found[k] * product.serving[0] / 100, u))))))),
    h("p", { class: "meta" }, "Compares equal weights of food, not servings. ", h("a", { href: "#/about" }, "How the grade works")));
}

export async function swapPanel(product) {
  if (!product.grade) return null;
  if (product.grade === "A") return h("section", { class: "panel" }, h("h2", {}, "Healthier swap"), h("p", {}, "This already has the best grade."));
  const s = await settings(), { fit, left } = await swaps(product);
  const hidden = left > 0 && h("p", { class: "meta" }, `${many(left, "swap")} left out because of your dietary needs.`);
  if (!fit.length) return h("section", { class: "panel" }, h("h2", {}, "Healthier swap"),
    h("p", {}, left ? "None of the closest swaps fit your dietary needs." : "We didn’t find a similar product with a clearly better grade."), hidden);
  const [best, ...others] = fit, { better, worse } = compare(product, best.product, s), a = facts(product, s), b = facts(best.product, s);
  const wins = (k, x, y) => (LOW_IS_GOOD.includes(k) && y < x) || (HIGH_IS_GOOD.includes(k) && y > x);
  const link = p => h("a", { href: `#/product/${p.code}` }, p.name);
  return h("section", { class: "panel" }, h("h2", {}, "Healthier swap"),
    h("div", { class: "verdict" }, thumb(best.product), h("div", {}, h("p", { class: "name" }, link(best.product)),
      h("p", { class: "meta" }, `${best.product.brand} · ${matchWord(best.closeness)}, ${best.closeness} of 100`), addButton({ code: best.product.code }))),
    dietLine(best.diet),
    better.length > 0 && h("p", {}, h("b", {}, "Better: "), `${better.join(", ")}.`),
    worse.length > 0 && h("p", {}, h("b", {}, "But: "), `${worse.join(", ")}.`),
    h("div", { class: "scroll" }, h("table", { class: "plain" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, `Per ${unit(product)}`), h("th", { scope: "col" }, "This one"), h("th", { scope: "col" }, "The swap"))),
      h("tbody", {}, LINES.map(([k, name, u]) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, amount(a[k], u)),
        h("td", { class: wins(k, a[k], b[k]) && a[k] !== null && b[k] !== null ? "win" : null }, amount(b[k], u))))))),
    h("details", {}, h("summary", {}, "How close is it?"), h("table", { class: "plain" }, h("tbody", {}, Object.entries(best.parts).map(([name, v]) =>
      h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, `${v} of 100`))))),
      h("p", { class: "meta" }, "The swap is the better-graded product in the same category whose name shares the most words. This score shows how good the match is.")),
    others.length > 0 && h("details", {}, h("summary", {}, `${many(others.length, "other swap")}`), h("ul", { class: "rows" }, others.map(o =>
      h("li", { class: "with-grade" }, thumb(o.product), h("div", {}, link(o.product), h("span", { class: "meta" }, `${o.product.brand} · ${matchWord(o.closeness)}, ${o.closeness} of 100`), dietLine(o.diet)), addButton({ code: o.product.code }, "Add"))))),
    hidden, h("p", { class: "meta" }, "We can’t tell whether a product is still sold or near you."));
}

export async function recalls(product) {
  const [s, status] = await Promise.all([settings(), recallStatus()]);
  return recallPanel(status, { ...product, kind: s.categories[product.category] }, usdaFood(`${product.name} ${s.categories[product.category]} ${product.label ?? ""}`));
}

export async function needsPanel(product) {
  if (!needs().length) return h("p", { class: "meta" }, h("a", { href: "#/needs" }, "Set your dietary needs"), " to check every product against them.");
  return dietLine(checked(product, await settings()), true);
}
