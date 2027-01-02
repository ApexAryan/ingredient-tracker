// My products: saved in this browser, with what is new for each since the last visit.
import { item, numberOf } from "./catalog.js";
import { allergenLabel } from "./diet.js";
import { get, h, many } from "./dom.js";
import { thumb } from "./photos.js";
import { recallLine, recallsFor, recallStatus } from "./recalls.js";
import { saved, setSaved } from "./store.js";
import { day } from "./text.js";

/** What there is to know about a product right now: { recalls: [notice links], change: date of its newest label change }. */
export const current = (status, product, changes = []) => ({ recalls: recallsFor(status, product).open.map(r => r.url), change: changes[0]?.seen ?? null });
/** What was not there when the person last looked. */
export const news = (seen, now) => ({ recall: now.recalls.some(url => !(seen?.recalls ?? []).includes(url)), change: now.change !== null && now.change > (seen?.change ?? "") });

async function look(entry) {
  const at = await numberOf(entry.code);
  if (at === null) return null;
  const [product, status] = await Promise.all([item(at), recallStatus()]);
  const changes = product.changes === undefined ? [] : (await get(`changes/${product.changes}`))[product.code], now = current(status, product, changes);
  return { entry, product, status, latest: changes[0], now, fresh: news(entry.seen, now) };
}
const lookAll = async () => (await Promise.all(saved().map(look))).filter(Boolean);
/** How many saved products have something new. */
export const newCount = async () => (await lookAll()).filter(x => x.fresh.recall || x.fresh.change).length;

export const isSaved = code => saved().some(x => x.code === code);
export function saveButton(code) {
  const word = () => isSaved(code) ? "Saved" : "Save";
  const button = h("button", { type: "button", class: "small", "aria-pressed": String(isSaved(code)), onclick: async () => {
    if (isSaved(code)) setSaved(saved().filter(x => x.code !== code));
    else {
      const found = await look({ code });
      if (found) setSaved([...saved(), { code, seen: found.now }]);
    }
    button.textContent = word(); button.setAttribute("aria-pressed", String(isSaved(code)));
  } }, word());
  return button;
}

const names = found => found.map(a => allergenLabel(a).toLowerCase()).join(", ");
function line({ product, status, latest, fresh }) {
  const change = latest && h("p", { class: "meta" }, fresh.change && h("strong", { class: "flag" }, "New"), latest.now ? `Now lists ${names(latest.now)}: label first seen ${day(latest.seen)}` : `Label changed: first seen ${day(latest.seen)}`);
  const row = h("li", { class: "with-grade" }, thumb(product), h("div", {}, h("a", { href: `#/product/${product.code}` }, product.name), h("span", { class: "meta" }, product.brand),
    fresh.recall && h("strong", { class: "flag" }, "New recall"), recallLine(status, product), change || h("p", { class: "meta" }, "No label change found")),
    h("button", { type: "button", class: "small", "aria-label": `Remove ${product.name}`, onclick: () => { setSaved(saved().filter(x => x.code !== product.code)); row.remove(); } }, "Remove"));
  return row;
}

export async function minePage() {
  const all = await lookAll(), weight = x => (x.now.recalls.length ? 4 : 0) + (x.fresh.recall || x.fresh.change ? 2 : 0) + (x.latest?.now ? 1 : 0);
  // Everything shown now counts as seen the next time.
  const now = new Map(all.map(x => [x.product.code, x.now]));
  if (all.length) setSaved(saved().map(x => ({ ...x, seen: now.get(x.code) ?? x.seen })));
  const fresh = all.filter(x => x.fresh.recall || x.fresh.change).length;
  return ["My products", h("h1", {}, "My products"),
    h("p", {}, all.length ? `Recalls and label changes for ${many(all.length, "product")} you saved. ${fresh ? `${fresh} ${fresh > 1 ? "have" : "has"} something new since your last visit.` : "Nothing new since your last visit."}`
      : "Nothing saved yet. Open a product and press Save, then come back here to see its recalls and label changes."),
    h("ul", { class: "rows" }, all.sort((a, b) => weight(b) - weight(a)).map(line)),
    h("p", { class: "meta" }, "The list stays in this browser. Nothing is sent to you, so open this page to check. No warning here doesn’t mean a product is safe.")];
}
