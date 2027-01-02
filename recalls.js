// FDA recalls: the daily result, warnings for a product, and the Recalls page.
// A GitHub job writes the result to the "recalls" branch each day (.github/workflows/recalls.yml). checked is when FDA's weekly
// reports were read, and alerts when its early alerts were, which GitHub can't do.
import { h, many, n } from "./dom.js";
import { day, words } from "./text.js";

const DAILY = "https://raw.githubusercontent.com/ApexAryan/ingredient-tracker/recalls/", BUNDLED = "data/recalls/";
const LATE = 3, PAGE = 40; // days before the site says the check is late, and rows shown at a time
export const USDA = "https://www.fsis.usda.gov/recalls", FDA = "https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts";
const RISK = { 1: "FDA’s highest risk level: it could cause serious harm or death.", 2: "FDA’s middle risk level: it could cause temporary harm, and serious harm is unlikely.", 3: "FDA’s lowest risk level: it is unlikely to cause harm." };
const date = time => new Date(time).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" }); // in the reader's time zone
const SHORT = { 1: "High risk", 2: "Medium risk", 3: "Low risk" };

const loading = new Map();
const wait = name => name === "status.json" ? 5000 : 15000; // milliseconds. Every product page waits for status.json; the others are bigger.
/** Today's result, or the one published with the site when that can't be reached in time. */
function load(name) {
  if (!loading.has(name)) {
    const read = (from, options) => fetch(from + name, options).then(r => { if (!r.ok) throw new Error(`${name}: ${r.status}`); return r.json(); });
    loading.set(name, read(DAILY, { signal: AbortSignal.timeout(wait(name)) }).catch(() => read(BUNDLED)).catch(e => { loading.delete(name); throw e; }));
  }
  return loading.get(name);
}
/** Null when recalls can't be loaded, so the rest of the page still works. */
export const recallStatus = () => load("status.json").catch(e => { console.error(e); return null; });

/** The same rule as plain in ingredient_tracker/recalls.py. */
export const brandKey = text => (text ?? "").toUpperCase().replace(/['’]/g, "").replace(/[^A-Z0-9%&]+/g, " ").trim();

/** { open, past, brand }: recalls that name this barcode, and open ones from its brand that don't say which barcode. */
export function recallsFor(status, product) {
  const list = hits => (hits ?? []).map(i => status.recalls[i]);
  if (!status) return { open: [], past: [], brand: [] };
  const own = list(Object.hasOwn(status.products, product.code) ? status.products[product.code] : []), key = brandKey(product.brand);
  return { open: own.filter(r => r.open), past: own.filter(r => !r.open), brand: list(Object.hasOwn(status.brands, key) ? status.brands[key] : []) };
}
export const daysOld = (checked, now = Date.now()) => Math.floor((now - Date.parse(checked)) / 86400000);

/** What to say when a source hasn't been read for a while, or null. */
export function lateText(status, now) {
  const reports = daysOld(status.checked, now), alerts = daysOld(status.alerts, now);
  if (reports > LATE) return `Recalls were last checked ${many(reports, "day")} ago, so newer ones may be missing. `;
  return alerts > LATE ? `FDA’s early alerts were last read ${many(alerts, "day")} ago. A newer recall may be missing here until it is in FDA’s weekly report, which can take a month. ` : null;
}
const lateNote = status => lateText(status) && h("p", { class: "warn" }, lateText(status), h("a", { href: FDA }, "See FDA’s list"));
const dates = status => date(status.checked) === date(status.alerts) ? `Last checked ${date(status.checked)}.` : `FDA’s weekly reports last checked ${date(status.checked)}, its early alerts ${date(status.alerts)}.`;
const source = r => h("a", { href: r.url }, "Read the FDA notice");
const sentence = text => /[.!?…]$/.test(text) ? text : `${text}.`;

/** One line for lists and the cart, only when there is an open recall. */
export function recallLine(status, product) {
  const { open } = recallsFor(status, product);
  return open.length > 0 && h("p", { class: "recall" }, h("strong", {}, "Recalled. "), `${sentence(open[0].reason)} Check the lot code.`);
}

const details = r => h("dl", { class: "notes" }, [["Reason", r.reason], ["Risk", r.level && RISK[r.level]], ["Product in the notice", r.product], ["Lot codes and dates", r.lots], ["Sold in", r.where], ["Company", r.company], ["Started", day(r.date)]]
  .filter(([, text]) => text).map(([name, text]) => [h("dt", {}, name), h("dd", {}, text)]));

const COMMON = /^(?:with|from|organic|frozen|fresh|food|foods|product|products|natural|other|prepared|processed|pack|packs|ready|cooked|mixe?s?|flavor|flavored)$/;
const telling = text => new Set(brandKey(text).toLowerCase().split(" ").map(w => w.replace(/ies$/, "y").replace(/(?:es|s)$/, "")).filter(w => w.length > 3 && !COMMON.test(w)));
/** Whether a notice shares a telling word with the product, such as "cereal". Decides only which notices are opened first. */
export const related = (product, recall) => {
  const said = telling(recall.product);
  return [...telling(`${product.name} ${product.kind ?? ""}`)].some(w => said.has(w));
};

/** Everything FDA has said about a product. meat says whether USDA would handle its recalls. */
export function recallPanel(status, product, meat) {
  const usda = meat && h("p", { class: "meta" }, "USDA, not FDA, handles most meat, poultry and egg recalls. They aren’t checked here. ", h("a", { href: USDA }, "See USDA’s list"));
  if (!status) return h("section", { class: "stack near" }, h("p", { class: "warn" }, "Recalls didn’t load, so this product wasn’t checked. ", h("a", { href: FDA }, "See FDA’s list")), usda);
  const { open, past, brand } = recallsFor(status, product);
  return h("section", { class: "stack near" }, lateNote(status),
    open.map(r => h("div", { class: "alert" }, h("h2", {}, "Recalled"),
      h("p", {}, "An open FDA recall lists this barcode. Usually only some packages are affected, so check the lot code or date on yours. If it matches, or you can’t tell, don’t eat it."), details(r), h("p", {}, source(r)))),
    brand.length > 0 && h("details", { class: "alert maybe", open: brand.some(r => related(product, r)) }, h("summary", {}, `${product.brand} has ${brand.length > 1 ? `${brand.length} open FDA recalls` : "an open FDA recall"}. Is this product in ${brand.length > 1 ? "one" : "it"}?`),
      h("p", {}, `We can’t tell, because ${brand.length > 1 ? "the notices don’t" : "the notice doesn’t"} give a barcode we have. Compare the product with yours.`),
      h("ul", {}, [...brand].sort((a, b) => related(product, b) - related(product, a)).slice(0, 5).map(r => h("li", {}, `${sentence(r.product)} ${sentence(r.reason)} ${day(r.date)}. `, source(r)))),
      brand.length > 5 && h("p", {}, h("a", { href: `#/recalls/${encodeURIComponent(product.brand)}` }, `See all ${brand.length}`))),
    past.length > 0 && h("details", {}, h("summary", {}, many(past.length, "past recall")), past.map(r => [details(r), h("p", {}, source(r))])),
    h("p", { class: "meta" }, open.length ? "" : "No open FDA recall lists this barcode. That doesn’t prove it is safe: many notices give no barcode. ", dates(status)), usda);
}

/** Rows of the full list that fit the filters. row: [date, brand, product, reason, level, open, url, barcodes] */
export function pick(rows, { text = "", level = "", open = true, ours = false }) {
  const terms = words(text.replace(/['’]/g, ""));
  return rows.filter(r => (!open || r[5]) && (!ours || r[7].length) && (!level || String(r[4]) === level)
    && terms.every(t => `${r[1]} ${r[2]} ${r[3]} ${r[7].join(" ")}`.toLowerCase().replace(/['’]/g, "").includes(t)));
}

/** Recalls from one month like "2026-10", or null when they don't go back that far or can't be loaded. */
export async function recallsIn(month) {
  const full = await load("recalls.json").catch(e => { console.error(e); return null; }), all = full?.recalls ?? [];
  return all.length && month >= all.at(-1)[0].slice(0, 7) ? all.filter(([date]) => date.startsWith(month)) : null;
}

export async function recallsPage(query = "") {
  const [status, full] = await Promise.all([recallStatus(), load("recalls.json")]);
  const ul = h("ul", { class: "rows" }), count = h("span", { class: "meta", "aria-live": "polite" });
  const more = h("button", { type: "button", onclick: () => show() }, "Show more");
  const box = h("input", { type: "search", value: query, placeholder: "Brand, food or reason, like listeria", "aria-label": "Search recalls", autocomplete: "off" });
  const level = h("select", { "aria-label": "Risk level" }, [["", "Any risk level"], ["1", "High risk"], ["2", "Medium risk"], ["3", "Low risk"]].map(([v, t]) => h("option", { value: v }, t)));
  const open = h("input", { type: "checkbox", checked: true }), ours = h("input", { type: "checkbox" });
  let picked = [], shown = 0;
  const line = ([date, brand, product, reason, risk, isOpen, url, codes]) => h("li", {}, h("a", { href: url }, brand), h("time", { datetime: date }, day(date)),
    h("p", { class: "wide" }, product), h("p", { class: "wide gone" }, reason),
    h("span", { class: "meta" }, [risk ? SHORT[risk] : "Risk not rated yet", isOpen ? "Open" : "Past"].join(" · "),
      codes.length > 0 && [" · On this site: ", codes.slice(0, 3).map((c, i) => [i ? ", " : "", h("a", { href: `#/product/${c}` }, c)]), codes.length > 3 && ` and ${codes.length - 3} more`]));
  const show = () => { ul.append(...picked.slice(shown, shown + PAGE).map(line)); shown = Math.min(shown + PAGE, picked.length); more.hidden = shown >= picked.length; };
  const apply = () => {
    picked = pick(full.recalls, { text: box.value, level: level.value, open: open.checked, ours: ours.checked });
    ul.replaceChildren(); shown = 0; show();
    count.textContent = picked.length ? many(picked.length, "recall") : "No recalls match.";
  };
  box.addEventListener("input", apply);
  for (const x of [level, open, ours]) x.addEventListener("change", apply);
  apply();
  return ["Recalls", h("h1", {}, "Food recalls"),
    h("p", {}, `Every food recall FDA has posted since ${day(status?.since ?? "2024-01-01")}. ${status ? `${n(Object.keys(status.products).length)} products on this site are named in one by barcode. ` : ""}${dates(full)}`),
    lateNote(full),
    h("p", { class: "warn" }, "Most meat, poultry and egg recalls are missing here. USDA handles those and doesn’t let programs read its list. ", h("a", { href: USDA }, "See USDA’s recalls")),
    box, h("div", { class: "filters" }, level, h("label", {}, open, "Open recalls only"), h("label", {}, ours, "Products on this site"), count), ul, more];
}
