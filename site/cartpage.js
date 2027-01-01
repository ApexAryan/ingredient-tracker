// The setup questions and the grocery cart.
import { ACTIVITY, assess, NUTRIENTS, nutrition, sources, suggest, targets, totals } from "./cart.js";
import { checked, find, item, numberOf, settings, swaps } from "./catalog.js";
import { ALLERGENS, check, DIETS, needLabel } from "./diet.js";
import { get, h, many, n } from "./dom.js";
import { facts } from "./health.js";
import { dietLine } from "./product.js";
import { thumb } from "./photos.js";
import { recallLine, recallsFor, recallStatus } from "./recalls.js";
import * as store from "./store.js";

const PERIODS = [[1, "A day"], [7, "A week"], [14, "2 weeks"], [30, "A month"]];
const LB = 0.45359237, INCH = 2.54;
const field = (label, input, hint) => h("label", { class: "field" }, h("span", {}, label), input, hint && h("span", { class: "meta" }, hint));
const number = (name, value, min, max, more = {}) => h("input", { type: "number", name, value, min, max, inputmode: "decimal", ...more });
const choice = (name, options, value) => h("select", { name }, options.map(([v, text]) => h("option", { value: v, selected: String(v) === String(value ?? "") }, text)));

export function needsPage(after = "#/cart") {
  const p = store.profile() ?? {}, inches = p.cm ? Math.round(p.cm / INCH) : null;
  const box = need => h("label", { class: "tick" }, h("input", { type: "checkbox", name: "needs", value: need, checked: (p.needs ?? []).includes(need) }), needLabel(need));
  const form = h("form", { class: "setup", onsubmit: e => {
    e.preventDefault();
    const f = new FormData(form), num = k => Number(f.get(k)) || null, feet = num("feet"), pounds = num("pounds");
    store.save({ profile: { age: num("age"), sex: f.get("sex"), cm: feet ? (feet * 12 + (num("inches") ?? 0)) * INCH : null, kg: pounds ? pounds * LB : null, activity: f.get("activity"),
      pregnant: f.has("pregnant"), people: num("people") ?? 1, days: num("days") ?? 7, needs: f.getAll("needs") } });
    if (location.hash === after) dispatchEvent(new Event("hashchange")); else location.hash = after;
  } },
    h("fieldset", {}, h("legend", {}, "Foods to avoid or limit"), h("div", { class: "ticks" }, DIETS.map(box)), h("h3", {}, "Allergens"), h("div", { class: "ticks" }, ALLERGENS.map(box))),
    h("fieldset", {}, h("legend", {}, "About you"), h("p", { class: "meta" }, "Used to estimate how much food you need. Leave any of these blank to use the 2,000 calories US labels assume."),
      h("div", { class: "fields" }, field("Age", number("age", p.age, 4, 110)), field("Sex", choice("sex", [["", "Prefer not to say"], ["female", "Female"], ["male", "Male"]], p.sex)),
        h("div", { class: "field" }, h("span", { id: "height" }, "Height"), h("span", { class: "pair", role: "group", "aria-labelledby": "height" }, number("feet", inches ? Math.floor(inches / 12) : null, 3, 7, { "aria-label": "Feet" }), " ft ", number("inches", inches ? inches % 12 : null, 0, 11, { "aria-label": "Inches" }), " in")),
        field("Weight in pounds", number("pounds", p.kg ? Math.round(p.kg / LB) : null, 30, 700)),
        field("Activity", choice("activity", Object.entries(ACTIVITY).map(([k, [text]]) => [k, text]), p.activity))),
      h("label", { class: "tick" }, h("input", { type: "checkbox", name: "pregnant", checked: Boolean(p.pregnant) }), "Pregnant or breastfeeding")),
    h("fieldset", {}, h("legend", {}, "Shopping for"), h("div", { class: "fields" }, field("People", number("people", p.people ?? 1, 1, 20), "Each is assumed to need about what you do"), field("Days", number("days", p.days ?? 7, 1, 90)))),
    h("div", { class: "buttons" }, h("button", { type: "submit", class: "main" }, "Save and go to the cart"),
      store.profile() && h("button", { type: "button", onclick: () => { if (confirm("Erase your answers, your cart and your saved products from this browser?")) { store.erase(); location.hash = "#/"; } } }, "Erase everything")),
    h("p", { class: "meta" }, "Your answers, cart and saved products stay in this browser. They are never sent anywhere."),
    h("p", { class: "meta" }, "This is general guidance, not medical advice. If you have a health condition, ask a doctor or dietitian."));
  return ["Your needs", h("h1", {}, "Your needs"), form];
}

/** A cart entry with its product and everything needed to count it. */
async function load(entry) {
  const s = await settings();
  if (entry.basic) {
    const food = (await get("basics")).find(b => b.name === entry.basic);
    return food && { entry, name: food.name, meta: `Basic food · ${food.package}`, grade: food.grade, size: entry.size ?? food.grams, unit: "g", facts: food.facts, label: food.label, diet: basicDiet(food) };
  }
  const at = await numberOf(entry.code);
  if (at === null) return null;
  const [product, status] = await Promise.all([item(at), recallStatus()]);
  return { entry, product, recall: recallLine(status, product), recalled: recallsFor(status, product).open.length > 0, name: product.name, meta: product.brand, grade: product.grade, size: entry.size ?? product.package?.[0] ?? null, unit: product.package?.[1] ?? product.serving?.[1] ?? "g",
    facts: facts(product, s), label: product.label, diet: checked(product, s) };
}
const basicDiet = food => store.needs().length ? check({ name: food.name, label: food.label, serving: [food.daily, "g"], verified: "2024-01-01" }, store.needs(), food.facts) : null;
const counted = x => ({ size: x.size, count: x.entry.count, used: x.entry.used, facts: x.facts, label: x.label, item: x });

const show = (key, x) => { const v = Math.abs(x) >= 10 ? Math.round(x) : Math.round(x * 10) / 10; return `${n(v)}${NUTRIENTS[key].unit && ` ${NUTRIENTS[key].unit}`}`; };
const quarters = used => Math.ceil(used * 4 - 0.01) / 4;
const low = key => NUTRIENTS[key].name.toLowerCase();

function totalsPanel(rows, days, people) {
  const word = { low: "Low", ok: "On target", high: "Too high", pace: "Running high" };
  const goal = ({ key, min, max }) => min && max ? `${n(Math.round(min))} to ${show(key, max)}` : min ? `at least ${show(key, min)}` : `under ${show(key, max)}`;
  return h("section", { class: "facts" }, h("h2", {}, "What this cart adds up to"),
    h("p", { class: "meta" }, `For ${many(people, "person").replace("persons", "people")} over ${many(days, "day")}`),
    h("table", { class: "totals" }, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Nutrient"), h("th", { scope: "col" }, "In the cart"), h("th", { scope: "col" }, "Goal"), h("th", { scope: "col" }, "Result"))),
      h("tbody", {}, rows.map(r => h("tr", {}, h("th", { scope: "row" }, NUTRIENTS[r.key].name, h("span", { class: `meter ${r.state}`, "aria-hidden": "true" }, h("span", { style: `width:${Math.min(100, 100 * r.have / (r.max ?? r.min))}%` }))),
        h("td", {}, show(r.key, r.have)), h("td", {}, goal(r)), h("td", { class: `state ${r.state}` }, word[r.state]))))));
}

async function advice(all, have, target, rows) {
  const counts = all.map(counted), basics = (await get("basics")).filter(b => basicDiet(b)?.status !== "conflict" && basicDiet(b)?.status !== "unclear");
  const out = [], covered = have.kcal / target.needs.kcal.aim;
  if (covered < 0.9) out.push(h("p", {}, `This cart has about ${Math.round(100 * covered)}% of the calories needed. If you’ll also eat out or have food at home, that may be fine.`));
  for (const { key, short, foods } of suggest(have, target, basics)) {
    out.push(h("div", { class: "tip" }, h("h3", {}, `About ${show(key, short)}${key === "kcal" ? " calories" : ""} short on ${key === "kcal" ? "food" : low(key)}`), h("p", {}, foods.length > 1 ? "Any one of these would help most:" : "This would help most:"),
      h("ul", { class: "rows" }, foods.map(({ food, packs, used, adds }) => h("li", { class: "with-grade" }, thumb(food),
        h("div", {}, h("b", {}, food.name), h("span", { class: "meta" }, `${packs} × ${food.package}${quarters(used) < 1 ? `, about ${quarters(used) * 100}% used` : ""}: adds ${show(key, adds)}${key === "kcal" ? " calories" : ` of ${low(key)}`}`)),
        h("button", { type: "button", class: "small", onclick: () => store.put({ basic: food.name, count: packs, used: quarters(used) }) }, "Add"))))));
  }
  for (const r of rows.filter(x => ["high", "pace"].includes(x.state) && x.key !== "kcal").sort((a, b) => b.have / b.max - a.have / a.max).slice(0, 3)) {
    const [top] = sources(counts, r.key);
    if (!top) continue;
    const x = top.entry.item, better = x.product ? (await swaps(x.product)).fit.find(o => (o.product.facts ? facts(o.product, loaded)[r.key] ?? Infinity : Infinity) <= 0.8 * (x.facts[r.key] ?? 0)) : null;
    out.push(h("div", { class: "tip" }, h("h3", {}, r.state === "high" ? `${show(r.key, r.have - r.max)} too ${r.key === "carbs" ? "many" : "much"} ${low(r.key)}` : `${NUTRIENTS[r.key].name} ${r.key === "carbs" ? "are" : "is"} running high for this much food`),
      h("p", {}, `${Math.round(100 * top.share)}% comes from ${x.name}.${better ? "" : " Try less of it."}`),
      better && h("div", { class: "swapline" }, thumb(better.product), h("div", {}, h("a", { href: `#/product/${better.product.code}` }, better.product.name),
        h("span", { class: "meta" }, `${better.product.brand} · ${show(r.key, x.facts[r.key] - facts(better.product, loaded)[r.key])} less ${low(r.key)} per 100 ${x.unit}`)),
        h("button", { type: "button", class: "small", onclick: () => store.replace(x.entry, better.product.code) }, "Swap"))));
  }
  const over = rows.find(r => r.key === "kcal" && r.state === "high");
  if (over) out.push(h("div", { class: "tip" }, h("h3", {}, `${show("kcal", over.have - over.max)} calories more than needed`), h("p", {}, "If some of it will last longer than this trip, set how much you’ll use.")));
  if (out.length === 0) out.push(h("p", {}, "Nothing is missing, and nothing is too high."));
  return h("section", { class: "stack", "aria-live": "polite" }, h("h2", {}, "What to change"), out);
}
let loaded; // the settings

function line(x) {
  const { entry } = x, set = more => store.change(entry, more), missing = !x.size, title = x.product ? h("a", { href: `#/product/${x.product.code}` }, x.name) : h("b", {}, x.name);
  const step = (by, sign, word) => h("button", { type: "button", class: "small", "aria-label": `${word} ${x.name}`, onclick: () => entry.count + by > 0 ? set({ count: entry.count + by }) : store.remove(entry) }, sign);
  return h("li", { class: "item" }, thumb(x.product ?? x), h("div", { class: "what" }, title, h("span", { class: "meta" }, x.meta), x.recall, dietLine(x.diet),
    !x.facts && h("p", { class: "diet unclear" }, "Not counted: no nutrition facts on record."),
    x.product?.prepared && h("p", { class: "meta" }, "The label gives nutrition for the prepared food, so this count is rough.")),
    h("div", { class: "controls" }, h("span", { class: "count" }, step(-1, "−", "One less"), h("span", { "aria-label": `${entry.count} in the cart` }, entry.count), step(1, "+", "One more")),
      h("label", { class: missing ? "ask" : null }, missing ? "Package size? " : "Package ", h("input", { type: "number", min: 1, max: 50000, value: x.size ? Math.round(x.size) : null, onchange: e => set({ size: Number(e.currentTarget.value) || undefined }) }), ` ${x.unit}`),
      h("label", {}, "Use ", h("select", { onchange: e => set({ used: Number(e.currentTarget.value) }) }, [[1, "all of it"], [0.75, "three quarters"], [0.5, "half"], [0.25, "a quarter"], [0.1, "a tenth"]].map(([v, t]) => h("option", { value: v, selected: v === entry.used }, t)))),
      h("button", { type: "button", class: "text", "aria-label": `Remove ${x.name}`, onclick: () => store.remove(entry) }, "Remove")));
}

/** Search box that adds straight to the cart. */
function adder() {
  const out = h("ul", { class: "rows" }), input = h("input", { type: "search", placeholder: "Add a food or product", "aria-label": "Add a food or product", autocomplete: "off" });
  let timer, turn = 0;
  const run = async () => {
    const mine = ++turn, text = input.value.trim();
    if (text.length < 2) return out.replaceChildren();
    const s = await settings(), words = text.toLowerCase().split(/\s+/);
    const plain = (await get("basics")).filter(b => words.every(w => b.name.toLowerCase().includes(w.replace(/s$/, "")))).slice(0, 3);
    const status = await recallStatus(), products = await Promise.all((await find(text)).found.slice(0, 8).map(item));
    if (mine !== turn) return;
    const add = entry => h("button", { type: "button", class: "small", onclick: () => { store.put(entry); input.value = ""; out.replaceChildren(); input.focus(); } }, "Add");
    out.replaceChildren(...plain.map(b => h("li", { class: "with-grade" }, thumb(b), h("div", {}, h("b", {}, b.name), h("span", { class: "meta" }, `Basic food · ${b.package}`), dietLine(basicDiet(b))), add({ basic: b.name }))),
      ...products.map(p => h("li", { class: "with-grade" }, thumb(p), h("div", {}, h("a", { href: `#/product/${p.code}` }, p.name), h("span", { class: "meta" }, [p.brand, p.weight].filter(Boolean).join(" · ")), recallLine(status, p), dietLine(checked(p, s))), add({ code: p.code }))));
    if (!plain.length && !products.length) out.replaceChildren(h("li", {}, "Nothing matches."));
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => run().catch(console.error), 250); });
  return h("div", { class: "adder" }, input, out);
}

export async function cartPage() {
  if (!store.profile()) return needsPage();
  loaded = await settings();
  const body = h("div", { class: "cartbody" });
  let turn = 0;
  const draw = async () => {
    const mine = ++turn, p = store.profile();
    if (!p) return;
    const all = (await Promise.all(store.cart().map(load))).filter(Boolean), target = targets(p), have = totals(all.map(counted)), rows = assess(have, target);
    const period = h("div", { class: "tabs", role: "group", "aria-label": "How long is this cart for?" }, PERIODS.map(([d, text]) => h("button", { type: "button", "aria-pressed": String(p.days === d), onclick: () => store.save({ profile: { ...p, days: d } }) }, text)));
    const recalled = all.filter(x => x.recalled).length;
    const skipped = all.filter(x => !nutrition(counted(x))).length;
    const parts = [h("p", {}, `For ${many(p.people, "person").replace("persons", "people")}, ${many(p.days, "day")}${p.needs.length ? `. Checking for: ${p.needs.map(needLabel).join(", ")}` : ""}. `, h("a", { href: "#/needs" }, "Change your needs")), period,
      recalled > 0 && h("p", { class: "recall big" }, h("strong", {}, `${many(recalled, "item")} in this cart ${recalled > 1 ? "have" : "has"} an open recall. `), "Check the lot code before you buy or eat it."),
      target.general && h("p", { class: "warn" }, p.pregnant || (p.age && p.age < 18) ? "These goals are the general ones from US food labels. Needs differ for children, teens, and during pregnancy or breastfeeding, so ask a doctor or dietitian what is right."
        : "These goals are the general ones from US food labels. Add your age, height and weight for your own."),
      h("section", { class: "stack" }, h("h2", {}, "In the cart"), all.length ? h("ul", { class: "rows" }, all.map(line)) : h("p", {}, "Nothing yet. Add what you plan to buy."),
        skipped > 0 && h("p", { class: "warn" }, `${many(skipped, "item")} not counted, because the package size or nutrition is missing.`)),
      all.length > 0 && have.kcal > 0 && totalsPanel(rows, p.days, p.people), all.length > 0 && have.kcal > 0 && await advice(all, have, target, rows),
      h("p", { class: "meta" }, "Added sugar is an upper estimate when a label doesn’t list it. Vitamins and minerals aren’t checked. General guidance, not medical advice."),
      h("p", { class: "meta" }, "Goals: ", h("a", { href: "https://www.dietaryguidelines.gov/" }, "Dietary Guidelines for Americans, 2025–2030"), " and FDA’s ", h("a", { href: "https://www.fda.gov/food/nutrition-facts-label/daily-value-nutrition-and-supplement-facts-labels" }, "Daily Values"), ".")];
    if (mine !== turn) return;
    const focus = body.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
    body.replaceChildren(...parts.flat(Infinity).filter(Boolean));
    if (focus) body.querySelector(`[aria-label="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  };
  const redraw = () => { if (body.isConnected) draw().catch(console.error); else removeEventListener("cart", redraw); };
  await draw();
  addEventListener("cart", redraw);
  return ["Grocery cart", h("h1", {}, "Grocery cart"), adder(), body];
}
