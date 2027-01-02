// Brand pages, and two brands side by side within one category.
import { row, settings } from "./catalog.js";
import { get, h, many, n } from "./dom.js";
import { brandPath, shareButton } from "./links.js";
import { thumb } from "./photos.js";
import { brandKey, recallStatus } from "./recalls.js";
import { day } from "./text.js";

const PAGE = 40, FEW = 10, GRADES = ["A", "B", "C", "D", "E"];
const link = (key, text) => h("a", { href: `#/brand/${encodeURIComponent(key)}` }, text);
const percent = (part, all) => all ? `${Math.round(100 * part / all)}%` : "–";

async function brands() {
  const file = await get("brands");
  file.list ??= file.brands.map(([key, name, products, category, good, recent], i) => ({ key, name, products, category, good, recent, i }));
  return file;
}
/** Adds up rows of [category, ...counts] into { products, graded, grade_a, ... }. */
export const addUp = (rows, counts) => Object.fromEntries(counts.map((name, i) => [name, rows.reduce((sum, r) => sum + r[i + 1], 0)]));
/** Categories both brands sell, biggest shared one first. */
export const shared = (a, b) => a.map(r => [r[0], Math.min(r[1], b.find(x => x[0] === r[0])?.[1] ?? 0)]).filter(([, least]) => least > 0).sort((x, y) => y[1] - x[1]).map(([c]) => c);

/** The brand's page link when it has one, else its plain name. */
export async function brandLink(name) {
  const key = brandKey(name), known = (await brands()).list.some(b => b.key === key);
  return known ? link(key, name) : name;
}

function bar(t, minGraded) {
  if (t.graded < minGraded) return h("p", { class: "meta" }, `Only ${many(t.graded, "product")} with a health grade, too few to compare.`);
  const parts = GRADES.map(g => [g, t[`grade_${g.toLowerCase()}`]]);
  return h("div", {}, h("div", { class: "gradebar", role: "img", "aria-label": `Health grades: ${parts.map(([g, k]) => `${g} ${percent(k, t.graded)}`).join(", ")}` },
    parts.filter(([, k]) => k).map(([g, k]) => h("span", { class: `g${g}`, style: `flex-grow:${k}` }, k / t.graded >= 0.07 && g))),
    h("p", { class: "meta" }, parts.map(([g, k]) => `${g} ${percent(k, t.graded)}`).join(" · "), ` of ${n(t.graded)} graded${t.graded < FEW ? ", which is few" : ""}`));
}
const LINES = [["Products", t => n(t.products)], ["Graded A or B", t => percent(t.grade_a + t.grade_b, t.graded)], ["Changed their ingredients", t => `${n(t.changed_products)} (${percent(t.changed_products, t.products)})`],
  ["List an artificial dye", t => `${n(t.has_dye_now)} (${percent(t.has_dye_now, t.products)})`], ["Dropped artificial dyes", t => n(t.dropped_dyes)], ["Have a label from 2024 or later", t => percent(t.recent_labels, t.products)]];
const old = (name, t) => t.recent_labels / t.products < 0.5 && h("p", { class: "note" }, `${t.recent_labels / t.products < 0.005 ? "Almost none" : `Only ${percent(t.recent_labels, t.products)}`} of ${name}’s labels here are from 2024 or later, so today’s products may differ.`);

export async function brandsPage() {
  const [{ list }, s] = await Promise.all([brands(), settings()]);
  const box = h("input", { type: "search", placeholder: "Brand name", "aria-label": "Search brands", autocomplete: "off" }), ul = h("ul", { class: "rows" }), count = h("span", { class: "meta", "aria-live": "polite" });
  const category = h("select", { "aria-label": "Main category" }, h("option", { value: "" }, "All categories"), [...new Set(list.map(b => b.category))].map(c => [s.categories[c], c]).sort().map(([text, c]) => h("option", { value: c }, text)));
  const order = h("select", { "aria-label": "Order" }, h("option", { value: "products" }, "Most products first"), h("option", { value: "good" }, "Best grades first"));
  const more = h("button", { type: "button", onclick: () => show() }, "Show more");
  let picked = [], shown = 0;
  const show = () => {
    ul.append(...picked.slice(shown, shown + PAGE).map(b => h("li", {}, link(b.key, b.name), h("span", {}, b.good === null ? "" : `${b.good}% A or B`),
      h("span", { class: "meta" }, `${many(b.products, "product")} · most in ${s.categories[b.category]} · ${b.recent}% of labels from 2024 or later`))));
    shown += PAGE; more.hidden = shown >= picked.length;
  };
  const apply = () => {
    const key = brandKey(box.value);
    picked = list.filter(b => b.key.includes(key) && (!category.value || b.category === +category.value));
    if (order.value === "good") picked = picked.filter(b => b.good !== null).sort((a, b) => b.good - a.good || b.products - a.products);
    ul.replaceChildren(); shown = 0; show();
    count.textContent = picked.length ? many(picked.length, "brand") : "No brands match. Only brands with 20 or more products have a page.";
  };
  box.addEventListener("input", apply);
  for (const x of [category, order]) x.addEventListener("change", apply);
  apply();
  return ["Brands", h("h1", {}, "Brands"), h("p", {}, `Grades, label changes and recalls for ${n(list.length)} brands with 20 or more products. What a brand sells decides most of its grade, so compare brands within one category.`),
    box, h("div", { class: "filters" }, category, order, count), ul, more];
}

const products = async numbers => h("ul", { class: "rows" }, (await Promise.all((numbers ?? []).map(row))).map(p => h("li", { class: "with-grade" }, thumb(p), h("div", {}, h("a", { href: `#/product/${p.code}` }, p.name), h("span", { class: "meta" }, [p.weight, `label from ${p.year}`].filter(Boolean).join(" · "))))));

/** Returns null when there is no page for the brand. arg is "KEY" or "KEY/vs/KEY". */
export async function brandPage(arg) {
  const [first, second] = arg.split("/vs/").map(brandKey), [file, s, status] = await Promise.all([brands(), settings(), recallStatus()]);
  const load = async key => {
    const b = file.list.find(x => x.key === key);
    return b && { ...b, ...(await get(`brands/${Math.floor(b.i / file.perFile)}`))[key] };
  };
  const a = await load(first), b = second ? await load(second) : null;
  if (!a || (second && !b)) return null;
  return b ? versus(a, b, file, s) : one(a, file, s, status);
}

async function one(b, file, s, status) {
  const t = addUp(b.categories, file.counts), recalls = status && Object.hasOwn(status.brands, b.key) ? status.brands[b.key].map(i => status.recalls[i]) : [];
  const rivals = file.list.filter(x => x.category === b.category && x.key !== b.key).slice(0, 6), [best, worst] = await Promise.all([products(b.best), products(b.worst)]);
  const box = h("input", { type: "search", placeholder: "Another brand", "aria-label": "Compare with another brand", autocomplete: "off" }), found = h("div", { class: "buttons" });
  const offer = () => {
    const key = brandKey(box.value), picked = key ? file.list.filter(x => x.key !== b.key && x.key.includes(key)).sort((x, y) => y.key.startsWith(key) - x.key.startsWith(key)).slice(0, 6) : rivals;
    found.replaceChildren(...picked.map(x => h("a", { class: "button", href: `#/brand/${encodeURIComponent(`${b.key}/vs/${x.key}`)}` }, x.name)));
    if (!picked.length) found.replaceChildren("No brand with 20 or more products matches.");
  };
  box.addEventListener("input", offer); offer();
  return [b.name, h("h1", {}, b.name), h("p", { class: "meta" }, `${many(b.products, "product")} in ${b.categories.length} ${b.categories.length > 1 ? "categories" : "category"}, most in ${s.categories[b.category]} · `, h("a", { href: `#/search/${encodeURIComponent(b.name)}` }, "Search its products")), h("div", { class: "buttons" }, shareButton(b.name, brandPath(b.key))), old(b.name, t),
    h("section", { class: "panel" }, h("h2", {}, "Health grades"), bar(t, file.minGraded), h("p", { class: "meta" }, "The grade reflects what kind of food a brand sells as much as how it is made.")),
    h("section", { class: "stack" }, h("h2", {}, "Compare with"), box, found),
    h("section", { class: "facts" }, h("h2", {}, "In numbers"), h("table", {}, h("tbody", {}, LINES.map(([name, value]) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, value(t))))))),
    t.changed_products > 0 && h("p", {}, h("a", { href: `#/newest/${encodeURIComponent(b.key)}` }, `See its ingredient changes`)),
    status && h("section", { class: "stack" }, h("h2", {}, "Open recalls"), recalls.length ? h("p", {}, `FDA has ${many(recalls.length, "open recall")} from this brand that ${recalls.length > 1 ? "don’t" : "doesn’t"} give a barcode we have.`) : h("p", {}, "We found no open FDA recall under this brand’s name, apart from any shown on a product’s own page. That doesn’t prove there is none."),
      recalls.length > 0 && h("ul", {}, recalls.slice(0, 5).map(r => h("li", {}, `${r.product} ${r.reason} ${day(r.date)}. `, h("a", { href: r.url }, "Read the FDA notice")))), h("p", {}, h("a", { href: `#/recalls/${encodeURIComponent(b.name)}` }, "Search all recalls for this brand"))),
    b.best && h("section", { class: "two" }, h("div", {}, h("h2", {}, "Best graded"), best), h("div", {}, h("h2", {}, "Worst graded"), worst))];
}

function versus(a, b, file, s) {
  const both = shared(a.categories, b.categories), title = `${a.name} and ${b.name}`, head = [title, h("h1", {}, title), h("p", { class: "meta" }, link(a.key, `All about ${a.name}`), " · ", link(b.key, `All about ${b.name}`))];
  if (!both.length) return [...head, h("p", {}, "These brands have no category in common, so comparing them would say more about the food than the brand.")];
  const out = h("div", { class: "cartbody" }), pick = h("select", { "aria-label": "Category" }, both.map(c => h("option", { value: c }, s.categories[c])));
  const show = () => {
    const [x, y] = [a, b].map(z => addUp(z.categories.filter(r => r[0] === +pick.value), file.counts)), good = t => (t.grade_a + t.grade_b) / t.graded, enough = Math.min(x.graded, y.graded) >= file.minGraded;
    const gap = enough ? good(x) - good(y) : 0, few = Math.min(x.graded, y.graded) < 2 * FEW;
    out.replaceChildren(...[h("p", {}, !enough ? "Too few graded products here to say which does better." : Math.abs(gap) < 0.05 ? "About the same share is graded A or B." : `${gap > 0 ? a.name : b.name} has more products graded A or B: ${percent(gap > 0 ? good(x) : good(y), 1)} against ${percent(gap > 0 ? good(y) : good(x), 1)}.`, enough && few ? " One of them has few products here, so don’t read much into it." : ""),
      h("div", { class: "two" }, [[a, x], [b, y]].map(([z, t]) => h("section", { class: "panel" }, h("h2", {}, z.name), bar(t, file.minGraded)))),
      h("section", { class: "facts" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, s.categories[+pick.value]), h("th", { scope: "col" }, a.name), h("th", { scope: "col" }, b.name))),
        h("tbody", {}, LINES.map(([name, value]) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, value(x)), h("td", {}, value(y))))))),
      old(a.name, x), old(b.name, y)].filter(Boolean));
  };
  pick.addEventListener("change", show); show();
  return [...head, h("div", { class: "filters" }, h("label", {}, "Category", pick)), out];
}
