import { day, diff, ingredientName, words } from "./text.js";

const main = document.querySelector("#main"), box = document.querySelector("#q");
const PAGE = 40, RECENT = "2024-01-01";
const EXAMPLE = "16000196131"; // shown on the home page when present, else the first dye removal
const NOTABLE = ["RED 40", "YELLOW 5", "TITANIUM DIOXIDE", "HIGH FRUCTOSE CORN SYRUP", "PALM OIL", "SOYBEAN OIL",
  "SUNFLOWER OIL", "TBHQ", "BHT", "CARRAGEENAN", "SUCRALOSE", "NATURAL FLAVOR"];

let data;
const cache = new Map();
const get = path => {
  if (!cache.has(path)) cache.set(path, fetch(`data/${path}.json`).then(r => {
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return r.json();
  }).catch(e => { cache.delete(path); throw e; }));
  return cache.get(path);
};

/** Build an element. Label text always goes in as text, never as HTML. */
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
  return el;
}
const n = x => x.toLocaleString("en-US");
const many = (x, one) => `${n(x)} ${one}${x === 1 ? "" : "s"}`;

// products.json stores each product as a list to keep the file small.
const product = i => {
  const [barcode, name, brand, category, seen, verified, removed, added, count, smartlabel] = data.products[i];
  return { i, barcode, name, brand, category: data.categories[category], seen, verified, removed, added, count, smartlabel };
};
const ingredientLink = name => h("a", { href: `#/ingredient/${encodeURIComponent(name)}` }, ingredientName(name));
const joined = items => items.flatMap((x, i) => i ? [", ", x] : [x]);

function delta(removed, added) {
  const side = ([ids, more], cls, sign, word) => ids.length > 0 && h("span", { class: cls },
    `${sign} `, h("span", { class: "hidden" }, word), ids.map(i => ingredientName(data.ingredients[i])).join(", "), more ? ` and ${more} more` : "");
  if (!removed[0].length && !added[0].length) return h("div", { class: "delta" }, h("span", { class: "gone" }, "An ingredient is no longer organic"));
  return h("div", { class: "delta" }, side(removed, "gone", "−", "Removed "), side(added, "new", "+", "Added "));
}

/** entry: { i, seen, detail } where detail replaces the summary of the latest change. */
function row(entry) {
  const p = product(entry.i);
  return h("li", {},
    h("a", { href: `#/product/${p.barcode}` }, p.name),
    h("time", { datetime: entry.seen }, day(entry.seen)),
    h("span", { class: "meta" }, `${p.brand} · ${p.category}${p.smartlabel && entry.seen === p.seen ? " · from the brand’s SmartLabel" : ""}`),
    entry.detail ?? delta(p.removed, p.added));
}

/** A list with an optional filter bar. Shows PAGE rows at a time. */
function list(entries, { filters = true, empty = "No products match." } = {}) {
  const ul = h("ul", { class: "rows" }), count = h("span", { class: "meta", "aria-live": "polite" });
  const more = h("button", { type: "button", onclick: () => show() }, "Show more");
  let picked = entries, shown = 0;
  const show = () => {
    ul.append(...picked.slice(shown, shown + PAGE).map(row));
    shown = Math.min(shown + PAGE, picked.length);
    more.hidden = shown >= picked.length;
  };
  const recent = h("input", { type: "checkbox" });
  const totals = new Map();
  for (const e of entries) totals.set(data.products[e.i][3], (totals.get(data.products[e.i][3]) ?? 0) + 1);
  const category = h("select", { "aria-label": "Category" }, h("option", { value: "" }, "All categories"),
    [...totals].sort((a, b) => b[1] - a[1]).map(([c, k]) => h("option", { value: c }, `${data.categories[c]} (${n(k)})`)));
  const apply = () => {
    picked = entries.filter(({ i }) => (!recent.checked || data.products[i][5] >= RECENT)
      && (category.value === "" || data.products[i][3] === +category.value));
    ul.replaceChildren(); shown = 0; show();
    count.textContent = picked.length ? many(picked.length, "product") : empty;
  };
  recent.addEventListener("change", apply); category.addEventListener("change", apply);
  apply();
  return [filters && entries.length > 0 && h("div", { class: "filters" }, category,
    h("label", {}, recent, "Has a label from 2024 or later"), count), !(filters && entries.length > 0) && count, ul, more];
}

const marked = (parts, tag) => parts.flatMap((p, i) => [i ? " " : "", p.changed ? h(tag, {}, p.text) : p.text]);
function sides(change) {
  const [before, after] = change.rewrite ? [[{ text: change.old }], [{ text: change.new }]] : diff(change.old, change.new);
  return h("div", { class: "sides" },
    h("div", {}, h("h3", {}, "Before"), h("p", {}, marked(before, "del"))),
    h("div", {}, h("h3", {}, "After"), h("p", {}, marked(after, "ins"))));
}
function changePanel(change, heading) {
  const line = (label, names, cls) => names.length > 0 && h("div", {}, h("dt", {}, label), h("dd", { class: cls }, joined(names.map(ingredientLink))));
  return h("article", { class: "change" }, h("h2", {}, heading),
    change.rewrite && h("p", { class: "warn" }, "The whole ingredient list is different. This may be another product sold under the same barcode."),
    h("dl", {}, line("Removed", change.removed, "gone"), line("Added", change.added, "new"), line("No longer organic", change.organic, "gone")),
    sides(change));
}
const heading = change => change.url ? `Newer label on the brand’s SmartLabel page, dated ${day(change.seen)}` : `New label first seen by USDA ${day(change.seen)}`;
const history = async p => (await get(`changes/${Math.floor(p.i / data.perFile)}`))[p.barcode];

const pages = {
  async home() {
    const s = data.summary, dyes = await get("dyes");
    const found = dyes.find(d => data.products[d[0]][0] === EXAMPLE) ?? dyes[0];
    const p = product(found[0]), change = (await history(p)).changes.find(c => c.seen === found[1]);
    const way = (href, count, title, text) => h("li", {}, h("a", { href }, h("strong", {}, n(count)), h("div", {}, h("b", {}, title), h("span", {}, text))));
    return [null,
      h("div", { class: "home" },
        h("div", { class: "stack" }, h("h1", {}, "Same barcode, different ingredients."),
          h("p", {}, `We compared the labels USDA keeps for ${n(s.tracked)} US grocery products${s.smartlabel ? `, plus ${n(s.smartlabel)} newer ones from brands’ SmartLabel pages,` : ""} and found the ones whose ingredient list changed. The newest label is from ${day(s.latest)}.`)),
        h("ul", { class: "ways" },
          way("#/dyes", s.dyes, "dropped artificial dyes", "Listed one like Red 40 before, and don’t now"),
          way("#/organic", s.organic, "lost “organic”", "An ingredient is no longer listed as organic"),
          way("#/newest", s.changed, "changed ingredients", "Something was added, removed or swapped"))),
      h("section", { class: "stack" }, h("h2", {}, "One example"),
        h("p", {}, h("a", { href: `#/product/${p.barcode}` }, p.name), ` by ${p.brand}`), changePanel(change, heading(change))),
      h("section", { class: "facts" }, h("h2", {}, "Look up an ingredient"),
        h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Number of products"), h("th", { scope: "col" }, "Removed it"), h("th", { scope: "col" }, "Added it"))),
          h("tbody", {}, NOTABLE.map(name => [name, data.ingredients.indexOf(name)]).filter(([, i]) => i >= 0).map(([name, i]) =>
            h("tr", {}, h("th", { scope: "row" }, ingredientLink(name)), h("td", {}, n(data.uses[i][0])), h("td", {}, n(data.uses[i][1]))))))),
    ];
  },

  async dyes() {
    const entries = (await get("dyes")).map(([i, seen, unnamed, removed]) => ({ i, seen,
      detail: h("div", { class: "delta" }, h("span", { class: "gone" }, `− ${removed.map(x => ingredientName(data.ingredients[x])).join(", ") || "Numbered dyes (see the label)"}`),
        unnamed && h("span", {}, "Still lists a color without naming it")) }));
    return ["Dropped artificial dyes", h("h1", {}, "Dropped artificial dyes"),
      h("p", {}, "These products used to list a numbered dye such as Red 40 or Yellow 5. Their latest label doesn’t. The date is when the new label was first seen, so the recipe may have changed earlier."),
      list(entries)];
  },

  async organic() {
    const entries = (await get("organic")).map(([i, seen, names]) => ({ i, seen,
      detail: h("div", { class: "delta" }, h("span", { class: "gone" }, `No longer organic: ${names.slice(0, 5).map(x => ingredientName(data.ingredients[x])).join(", ")}${names.length > 5 ? ` and ${names.length - 5} more` : ""}`)) }));
    return ["Lost organic", h("h1", {}, "Lost “organic”"),
      h("p", {}, "At least one ingredient was listed as organic before and is still there, but without the word organic. Labels that mark organic ingredients with a footnote symbol are left out, so the real number is probably higher."),
      list(entries)];
  },

  async newest() {
    return ["Newest changes", h("h1", {}, "Newest changes"),
      h("p", {}, "Every product with an ingredient change or a lost “organic”, newest label first. About 1 in 5 may be only a wording difference, so check the two labels."),
      list(data.products.map((p, i) => ({ i, seen: p[4] })))];
  },

  async product(barcode) {
    const i = data.products.findIndex(p => p[0] === barcode);
    if (i < 0) return pages.missing("We have no ingredient change for that barcode.");
    const p = product(i), { owner, weight, fdc, usda, page, changes } = await history(p);
    return [p.name, h("h1", {}, p.name),
      h("p", { class: "meta" }, [p.brand, owner?.toLowerCase() !== p.brand.toLowerCase() && owner, p.category, weight, `Barcode ${barcode}`].filter(Boolean).join(" · ")),
      h("p", {}, `USDA’s newest record of this label is from ${day(usda)}. `, h("a", { href: `https://fdc.nal.usda.gov/food-details/${fdc}/ingredients` }, "See the USDA record")),
      page && h("p", {}, `The brand’s SmartLabel page has a newer label, dated ${day(page[0])}. `, h("a", { href: page[1] }, "See the SmartLabel page")),
      p.verified < RECENT && h("p", { class: "warn" }, `USDA has no record of this label after ${p.verified.slice(0, 4)}, so today’s package may be different.`),
      h("p", { class: "meta" }, "Colored text in the labels marks every wording difference, even words that only moved. The Removed and Added lines show what changed."),
      changes.map(c => changePanel(c, heading(c)))];
  },

  async ingredient(name) {
    const i = data.ingredients.indexOf(name);
    if (i < 0) return pages.missing("No product in our data added or removed that ingredient.");
    const found = (await get(`ingredients/${i % data.ingredientFiles}`))[i];
    const sides = [["removed", "Removed it", "gone", "−"], ["added", "Added it", "new", "+"], ["organic", "No longer organic", "gone", "No longer organic:"]].filter(([k]) => found[k].length);
    const out = h("div", {}), tabs = h("div", { class: "tabs", role: "group", "aria-label": "Show products that" });
    const pick = ([k, , cls, sign], button) => {
      for (const b of tabs.children) b.setAttribute("aria-pressed", b === button);
      out.replaceChildren(...list(found[k].map(([p, seen]) => ({ i: p, seen,
        detail: h("div", { class: "delta" }, h("span", { class: cls }, `${sign} ${ingredientName(name)}`)) }))).filter(Boolean));
    };
    for (const s of sides) tabs.append(h("button", { type: "button", onclick: e => pick(s, e.currentTarget) }, `${s[1]} (${n(found[s[0]].length)})`));
    pick(sides[0], tabs.children[0]);
    return [ingredientName(name), h("h1", {}, ingredientName(name)),
      h("p", {}, "Products whose label added or removed this ingredient. Different spellings are grouped when we recognize them, so also try similar names."), tabs, out];
  },

  async search(query) {
    const terms = words(query);
    if (!terms.length) return pages.newest();
    index ??= data.products.map(p => `${p[1]} ${p[2]} ${p[0]}`.toLowerCase());
    const has = text => terms.every(t => text.includes(t));
    const hits = [];
    index.forEach((text, i) => { if (has(text)) hits.push({ i, seen: data.products[i][4] }); });
    const names = data.ingredients.map((name, i) => [name, data.uses[i][0] + data.uses[i][1]]).filter(([name]) => has(name.toLowerCase()))
      .sort((a, b) => b[1] - a[1]).slice(0, 8);
    return [`Search: ${query}`, h("h1", {}, `“${query}”`),
      names.length > 0 && h("p", {}, "Ingredients: ", joined(names.map(([name]) => ingredientLink(name)))),
      list(hits, { empty: "No changed products match. We only list products whose ingredients changed." })];
  },

  async about() {
    const s = data.summary;
    return ["About", h("div", { class: "about" }, h("h1", {}, "About this site"),
      h("h2", {}, "Where the labels come from"),
      h("p", {}, "Food companies send their labels to USDA’s public FoodData Central database. It keeps older versions, so two labels for the same barcode can be compared."),
      h("p", {}, `This site covers ${n(s.tracked)} products sold in the United States. It lists the ${n(s.changed)} with at least one ingredient change, and those that lost the word organic.`),
      s.smartlabel > 0 && h("p", {}, `USDA has little recent data for many brands. For ${n(s.smartlabel)} products we also use a newer label from the brand’s own SmartLabel page, with permission. ${n(s.smartlabelChanged)} of those show an ingredient change. They are always marked, with a link to the page.`),
      h("h2", {}, "How changes are found"),
      h("p", {}, "A program splits each label into ingredients and ignores differences in capitals, punctuation, spelling and order. What’s left counts as a change."),
      h("h2", {}, "How often it is right"),
      h("p", {}, "On 200 changes set aside for testing, about 8 in 10 of those it flagged were real, and it caught 97% of the real ones. Those 200 were USDA labels checked by AI, not by a person. SmartLabel changes were not part of that test and may be right less often. The before and after labels are always shown so you can judge."),
      h("h2", {}, "Limits"),
      h("ul", {},
        h("li", {}, "Dates are when USDA first showed a label, or when the brand last updated its SmartLabel page. The recipe may have changed earlier."),
        h("li", {}, "Many products have no recent record. Each product page shows the date of the newest one."),
        h("li", {}, "Companies sometimes reuse a barcode for a different product."),
        h("li", {}, "Label text can contain typing mistakes made before it reached USDA."),
        h("li", {}, "This is not allergy or medical advice. Always read the package.")))];
  },

  async missing(text = "That page doesn’t exist.") {
    return ["Not found", h("h1", {}, "Nothing here"), h("p", {}, text), h("p", {}, h("a", { href: "#/" }, "Go to the home page"))];
  },
};
let index, visit = 0;

async function show(event) {
  const id = ++visit;
  const [page = "home", ...rest] = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  let arg = rest.join("/");
  try { arg = decodeURIComponent(arg); } catch { /* keep it as typed */ }
  if (page === "main") return; // the skip link
  if (page !== "search" && document.activeElement !== box) box.value = "";
  if (page === "search" && document.activeElement !== box) box.value = arg;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === `#/${page}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  try {
    data ??= await get("products");
    const [title, ...content] = await (Object.hasOwn(pages, page) ? pages[page](arg) : pages.missing());
    if (id !== visit) return; // a newer page was opened while this one loaded
    document.title = title ? `${title} | Ingredient Tracker` : "Ingredient Tracker";
    main.replaceChildren(...content.flat(Infinity).filter(Boolean));
    if (event && page !== "search") { scrollTo(0, 0); main.focus({ preventScroll: true }); }
  } catch (error) {
    console.error(error);
    if (id === visit) main.replaceChildren(h("h1", {}, "The labels didn’t load"), h("p", {}, "Check your connection, then reload the page."));
  }
}

let timer;
const search = () => {
  clearTimeout(timer);
  const target = box.value.trim() ? `#/search/${encodeURIComponent(box.value.trim())}` : "#/";
  if (location.hash === target) return;
  // The first search adds a step to "back". Typing more only replaces it.
  if (location.hash.startsWith("#/search/")) { window.history.replaceState(null, "", target); show(); } else location.hash = target;
};
box.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });
document.querySelector("#search").addEventListener("submit", e => { e.preventDefault(); search(); });
addEventListener("hashchange", show);
show();
