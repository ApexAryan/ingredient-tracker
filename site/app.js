import { brandLink, brandPage, brandsPage } from "./brands.js";
import { cartPage, needsPage } from "./cartpage.js";
import { hasPage, productPath, shareButton } from "./links.js";
import { checked, find, isRecent, item, numberOf, row as findRow, settings } from "./catalog.js";
import { ALLERGENS, allergenLabel } from "./diet.js";
import { get, h, joined, many, n } from "./dom.js";
import { monthName, monthPage, months, newest } from "./months.js";
import { minePage, newCount, saveButton } from "./mine.js";
import { addButton, dietLine, healthPanel, needsPanel, recalls, swapPanel } from "./product.js";
import { photo, thumb } from "./photos.js";
import { brandKey, recallLine, recallsPage, recallStatus } from "./recalls.js";
import { openScanner } from "./scan.js";
import { cart, needs, saved } from "./store.js";
import { day, diff, ingredientName, words } from "./text.js";

const main = document.querySelector("#main"), box = document.querySelector("#q");
const PAGE = 40, FOUND = 20, RECENT = "2024-01-01";

let data; // the changed products, loaded only for the pages that list them
const changed = async () => { data ??= await get("products"); return data; };

// products.json stores each product as a list to keep the file small.
const product = i => {
  const [barcode, name, brand, category, seen, verified, removed, added, count, smartlabel] = data.products[i];
  return { i, barcode, name, brand, category: data.categories[category], seen, verified, removed, added, count, smartlabel };
};
const ingredientLink = name => h("a", { href: `#/ingredient/${encodeURIComponent(name)}` }, ingredientName(name));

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

/** Links between the four pages about label changes. */
const LISTS = [["newest", "All changes"], ["allergens", "New allergens"], ["dyes", "Dropped dyes"], ["organic", "Lost “organic”"]];
const lists = now => h("div", { class: "tabs", role: "group", "aria-label": "Label changes" }, LISTS.map(([page, text]) => h("a", { class: "button", href: `#/${page}`, "aria-current": page === now ? "page" : null }, text)));
const allergenNames = found => found.map(a => allergenLabel(a).toLowerCase()).join(", ");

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
    h("dl", {}, line("Removed", change.removed, "gone"), line("Added", change.added, "new"), line("No longer organic", change.organic, "gone"),
      change.allergens && h("div", {}, h("dt", {}, "Now lists"), h("dd", {}, h("b", {}, allergenNames(change.allergens)), ". The label before didn’t mention it, but it may have been incomplete."))),
    sides(change));
}
const heading = change => change.url ? `Newer label on the brand’s SmartLabel page, dated ${day(change.seen)}` : `New label first seen by USDA ${day(change.seen)}`;
/** Search results: FOUND at a time, because each one is looked up on its own. */
function results(found, s) {
  const ul = h("ul", { class: "rows" }), count = h("span", { class: "meta", "aria-live": "polite" });
  const more = h("button", { type: "button", onclick: () => show().catch(console.error) }, "Show more");
  const grade = h("select", { "aria-label": "Health grade" }, [["", "Any health grade"], ["A", "Grade A"], ["AB", "Grade A or B"], ["ABC", "Grade A, B or C"]].map(([v, t]) => h("option", { value: v }, t)));
  const recent = h("input", { type: "checkbox" });
  let picked = found, shown = 0, turn = 0;
  const line = async number => {
    // The ingredients are only needed to check them, so they are not loaded otherwise.
    const [p, status] = await Promise.all([needs().length ? item(number) : findRow(number), recallStatus()]), year = p.year ?? p.verified.slice(0, 4);
    return h("li", { class: "with-grade" }, thumb(p), h("div", {}, h("a", { href: `#/product/${p.code}` }, p.name),
      h("span", { class: "meta" }, [p.brand, p.weight, `label from ${year}`, (p.changed || p.changes !== undefined) && "ingredients changed"].filter(Boolean).join(" · ")), recallLine(status, p), dietLine(checked(p, s))), addButton({ code: p.code }, "Add"));
  };
  const show = async () => {
    const mine = turn, next = await Promise.all(picked.slice(shown, shown + FOUND).map(line));
    if (mine !== turn) return;
    ul.append(...next);
    shown += next.length;
    more.hidden = shown >= picked.length;
  };
  const apply = async () => {
    const mine = ++turn, letters = grade.value && await get("grades.txt");
    if (mine !== turn) return;
    picked = found.filter(i => (!recent.checked || isRecent(i, s)) && (!letters || grade.value.includes(letters[i])));
    ul.replaceChildren(); shown = 0;
    count.textContent = picked.length ? many(picked.length, "product") : "No products match.";
    await show();
  };
  for (const input of [grade, recent]) input.addEventListener("change", () => apply().catch(console.error));
  apply().catch(console.error);
  return [found.length > 0 && h("div", { class: "filters" }, grade, h("label", {}, recent, "Has a label from 2024 or later"), count), found.length === 0 && h("p", {}, "No products match. Try fewer or shorter words."), ul, more];
}

/** Every entry of a list. Each waits for products.json, which the rows need. */
const entries = {
  products: async () => (await changed()).products.map((p, i) => ({ i, seen: p[4] })),
  dyes: async () => (await changed(), await get("dyes")).map(([i, seen, unnamed, removed]) => ({ i, seen,
    detail: h("div", { class: "delta" }, h("span", { class: "gone" }, `− ${removed.map(x => ingredientName(data.ingredients[x])).join(", ") || "Numbered dyes (see the label)"}`),
      unnamed && h("span", {}, "Still lists a color without naming it")) })),
  organic: async () => (await changed(), await get("organic")).map(([i, seen, names]) => ({ i, seen,
    detail: h("div", { class: "delta" }, h("span", { class: "gone" }, `No longer organic: ${names.slice(0, 5).map(x => ingredientName(data.ingredients[x])).join(", ")}${names.length > 5 ? ` and ${names.length - 5} more` : ""}`)) })),
  allergens: async () => (await changed(), await get("allergens")).map(([i, seen, found]) => ({ i, seen, found,
    detail: h("div", { class: "delta" }, h("span", { class: "new" }, `+ Now lists ${allergenNames(found)}`)) })),
};

const pages = {
  async home() {
    const latest = newest(await months()), s = await settings(), way = (href, count, title, text) => h("li", {}, h("a", { href }, h("strong", {}, count), h("div", {}, h("b", {}, title), h("span", {}, text))));
    const [code, seen] = s.example ?? [], at = code ? await numberOf(code) : null, p = at === null ? null : await item(at);
    const change = p && (await get(`changes/${p.changes}`))[code].find(c => c.seen === seen);
    return [null,
      h("div", { class: "home" },
        h("div", { class: "stack" }, h("h1", {}, "What’s in it, and what’s better."),
          h("p", {}, `Search ${n(s.tracked)} US grocery products. See a health grade with the ingredients behind it, a similar product that grades better, and how the label has changed.`),
          h("p", { class: "buttons" }, h("a", { class: "button", href: "#/cart" }, "Build a grocery cart"), h("a", { class: "button", href: "#/needs" }, "Set dietary needs"))),
        h("ul", { class: "ways" },
          way("#/dyes", n(s.dyes), "dropped artificial dyes", "Listed one like Red 40 before, and don’t now"),
          way("#/organic", n(s.organic), "lost “organic”", "An ingredient is no longer listed as organic"),
          way("#/allergens", n(s.allergens), "now list an allergen", "Such as milk or sesame, which an older label didn’t mention"),
          way("#/newest", n(s.changed), "changed ingredients", "Something was added, removed or swapped"),
          way("#/month", n(latest.usda), `label changes in ${monthName(latest.month)}`, "The newest month from USDA, with that month’s recalls"))),
      change && h("section", { class: "stack" }, h("h2", {}, "Same barcode, different ingredients"),
        h("p", {}, h("a", { href: `#/product/${p.code}` }, p.name), ` by ${p.brand}`), changePanel(change, heading(change))),
      h("section", { class: "facts" }, h("h2", {}, "Look up an ingredient"),
        h("table", {}, h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Number of products"), h("th", { scope: "col" }, "Removed it"), h("th", { scope: "col" }, "Added it"))),
          h("tbody", {}, s.notable.map(([name, removed, added]) => h("tr", {}, h("th", { scope: "row" }, ingredientLink(name)), h("td", {}, n(removed)), h("td", {}, n(added))))))),
    ];
  },

  async dyes() {
    return ["Dropped artificial dyes", h("h1", {}, "Dropped artificial dyes"), lists("dyes"),
      h("p", {}, "These products used to list a numbered dye such as Red 40 or Yellow 5. Their latest label doesn’t. The date is when the new label was first seen, so the recipe may have changed earlier."),
      list(await entries.dyes())];
  },

  async organic() {
    return ["Lost organic", h("h1", {}, "Lost “organic”"), lists("organic"),
      h("p", {}, "At least one ingredient was listed as organic before and is still there, but without the word organic. Labels that mark organic ingredients with a footnote symbol are left out, so the real number is probably higher."),
      list(await entries.organic())];
  },

  async month(arg) { return await monthPage(arg, entries, list) ?? pages.missing("We have no label changes for that month."); },

  /** With a brand, only that brand's changes. */
  async newest(brand) {
    await changed();
    if (brand) {
      const key = brandKey(brand), theirs = (await entries.products()).filter(({ i }) => brandKey(data.products[i][2]) === key), name = theirs.length ? data.products[theirs[0].i][2] : brand;
      return [`Changes: ${name}`, h("h1", {}, `${name}: ingredient changes`), h("p", {}, h("a", { href: `#/brand/${encodeURIComponent(key)}` }, "Back to the brand"), " · ", h("a", { href: "#/newest" }, "All brands")), list(theirs)];
    }
    return ["Newest changes", h("h1", {}, "Newest changes"), lists("newest"),
      h("p", {}, "Every product with an ingredient change or a lost “organic”, newest label first. About 1 in 5 may be only a wording difference, so check the two labels."),
      list(await entries.products())];
  },

  async allergens() {
    const all = await entries.allergens();
    const mine = ALLERGENS.filter(a => needs().includes(a)), out = h("div", {}), tabs = h("div", { class: "tabs", role: "group", "aria-label": "Allergen" });
    const pick = (names, button) => {
      for (const b of tabs.children) b.setAttribute("aria-pressed", b === button);
      out.replaceChildren(...list(all.filter(e => e.found.some(a => names.includes(a)))).filter(Boolean));
    };
    const options = [...(mine.length ? [["Yours", mine]] : []), ["Any", ALLERGENS], ...ALLERGENS.filter(a => all.some(e => e.found.includes(a))).map(a => [allergenLabel(a), [a]])];
    for (const [text, names] of options) tabs.append(h("button", { type: "button", onclick: e => pick(names, e.currentTarget) }, `${text} (${n(all.filter(e => e.found.some(a => names.includes(a))).length)})`));
    pick(options[0][1], tabs.children[0]);
    return ["New allergens", h("h1", {}, "New allergens"), lists("allergens"),
      h("p", {}, "The newest label of these products lists an allergen that an older label didn’t mention. The recipe may have changed, or the older label may have been incomplete."),
      h("p", { class: "warn" }, "This list is not complete, and about 1 in 14 alerts is wrong. A product missing here can still contain an allergen, so always read the package."), tabs, out];
  },

  brands: brandsPage,
  async brand(key) { return await brandPage(key) ?? pages.missing("Only brands with 20 or more products have a page."); },
  mine: minePage,

  async product(barcode) {
    const at = await numberOf(barcode);
    if (at === null) return pages.missing("We have no product with that barcode.");
    const s = await settings(), p = await item(at), changes = p.changes === undefined ? [] : (await get(`changes/${p.changes}`))[p.code];
    const [recalled, health, swap, diet, brand] = await Promise.all([recalls(p), healthPanel(p), swapPanel(p), needsPanel(p), brandLink(p.brand)]);
    const alert = changes.find(c => c.now);
    return [p.name, h("div", { class: "top" }, h("div", { class: "stack" }, h("h1", {}, p.name),
      h("p", { class: "meta" }, brand, " · ", [p.owner, s.categories[p.category], p.weight, p.kitchen && "Sold to schools and restaurants", `Barcode ${p.code}`].filter(Boolean).join(" · ")),
      h("div", { class: "buttons" }, addButton({ code: p.code }), saveButton(p.code), shareButton(p.name, hasPage(p, s) && productPath(p.code)))), photo(p)),
      recalled, diet,
      alert && h("p", { class: "warn" }, h("b", {}, `Now lists ${allergenNames(alert.now)}. `), `A label first seen ${day(alert.seen)} names it, and the one before didn’t. The older label may have been incomplete.`),
      p.page && h("p", { class: "warn" }, `The brand’s SmartLabel page has a newer label, dated ${day(p.page[0])}. The grade uses USDA’s older one, so it may be out of date. `, h("a", { href: p.page[1] }, "See the SmartLabel page")),
      !p.page && p.verified < RECENT && h("p", { class: "warn" }, `USDA has no record of this label after ${p.verified.slice(0, 4)}, so today’s package and its grade may be different.`),
      health, swap,
      h("section", { class: "stack" }, h("h2", {}, "How the label changed"),
        h("p", {}, `USDA’s newest record of this label is from ${day(p.verified)}. `, h("a", { href: `https://fdc.nal.usda.gov/food-details/${p.fdc}/ingredients` }, "See the USDA record")),
        changes.length ? h("p", { class: "meta" }, "Colored text in the labels marks every wording difference, even words that only moved. The Removed and Added lines show what changed.")
          : h("p", {}, "We found no ingredient change in USDA’s records."),
        changes.map(c => changePanel(c, heading(c))))];
  },

  async ingredient(name) {
    await changed();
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
    if (!terms.length) return pages.home();
    const [s, { found, used }, known] = await Promise.all([settings(), find(query), get("names")]);
    const names = known.filter(([name]) => terms.every(t => name.toLowerCase().includes(t))).slice(0, 6);
    return [`Search: ${query}`, h("h1", {}, `“${query.replace(/^"|"$/g, "")}”`),
      used && h("p", { class: "note" }, "Showing results for ", h("b", {}, used), ". ", h("a", { href: `#/search/${encodeURIComponent(`"${query}"`)}` }, `Search for “${query}” instead`)),
      names.length > 0 && h("p", {}, "Label changes by ingredient: ", joined(names.map(([name]) => ingredientLink(name)))),
      results(found, s)];
  },

  recalls: recallsPage,
  cart: cartPage,
  needs: () => needsPage(),

  async about() {
    const s = await settings();
    return ["About", h("div", { class: "about" }, h("h1", {}, "About this site"),
      h("h2", {}, "Where the labels come from"),
      h("p", {}, "Food companies send their labels to USDA’s public FoodData Central database. It keeps older versions, so two labels for the same barcode can be compared."),
      h("p", {}, `USDA adds new labels about once a month. A program looks for them every week and adds them here by itself. The newest ones are from ${day(s.updated)}. Most brands send updates rarely, so many labels are still old. If a label is replaced twice between two checks, the one in between is missing until USDA’s next full release, about twice a year.`),
      h("p", {}, `This site covers ${n(s.tracked)} products sold in the United States. ${n(s.changed)} of them have at least one ingredient change.`),
      s.smartlabel > 0 && h("p", {}, `USDA has little recent data for many brands. For ${n(s.smartlabel)} products we also use a newer label from the brand’s own SmartLabel page, with permission. ${n(s.smartlabelChanged)} of those show an ingredient change. They are always marked, with a link to the page.`),
      h("h2", {}, "How the health grade works"),
      h("p", {}, "The grade starts from the published 2023 Nutri-Score formula. Calories, sugar, saturated fat and salt count against a food. Fiber, protein, and fruit, vegetables or beans count for it. It is our own calculation, not an official Nutri-Score, and no brand or agency has approved it."),
      h("p", {}, "We made four changes: points rise gradually instead of in jumps, sugar from plain fruit and milk counts half, whole grains count for a food, and a few additives count a little against it."),
      h("p", {}, `${n(s.graded)} products have a grade. The rest lack nutrition facts, have facts that don’t add up, or are things like alcohol and supplements.`),
      h("h3", {}, "How it was tested"),
      h("p", {}, "We compared it with the original formula on 200 pairs of similar foods set aside for testing. In the 138 pairs with a clear answer, the original picked the healthier food 87% of the time and ours 92%. An AI decided which food was healthier, using rules based on US guidelines written beforehand. No person checked them, and the AI had read the pairs before it designed our changes, so the real gap may be smaller."),
      h("p", {}, "As a second check, it was compared with FDA’s rule for calling a food “healthy”. Ours agreed slightly more often (92.0 against 90.4 of 100)."),
      h("h2", {}, "How swaps are chosen"),
      h("p", {}, "A swap is a product in the same category with a clearly better grade, whose name shares the most words. It never adds meat or fish to a food without it, and keeps claims like vegan or gluten free. We also built a more complex method, but it lost to this one in two blind tests, so we dropped it. Those were judged by AI too."),
      h("h2", {}, "Dietary needs and the grocery cart"),
      h("p", {}, "The dietary check looks for words in the ingredient list. It says “nothing found”, never “safe”, because labels can be old, cut off or wrong. Natural flavors are not flagged, even though their source is rarely listed. The cart compares what you add with US guidelines for your age, size and activity. Your answers stay in your browser."),
      h("h2", {}, "Photos"),
      h("p", {}, `${n(s.photos)} products have a photo. Most are taken by volunteers for `, h("a", { href: "https://world.openfoodfacts.org/" }, "Open Food Facts"), " and shared under ", h("a", { href: "https://creativecommons.org/licenses/by-sa/3.0/" }, "CC BY-SA"), ". Others come from brands’ SmartLabel pages, with permission. A photo can be old or show the wrong product."),
      h("p", {}, "Photos load from those sites, so they can see your internet address and which photo you opened, but not the page you were on."),
      h("h2", {}, "Recalls"),
      h("p", {}, "Every day a program reads FDA’s weekly recall reports, from 2024 on. FDA’s early alerts come out sooner, but its website turns automatic daily checks away, so those are read when we run a full check. Each page shows both dates. A product is marked as recalled only when the notice gives its barcode. Many notices don’t, so for those we show the brand’s open recalls and ask you to compare. We tried matching by product name too, but only 82 of 100 matches were right in a test judged by AI, so we don’t use it."),
      h("p", {}, "Most meat, poultry and egg recalls are missing, because USDA doesn’t let programs read its list. No warning here never means a product is safe."),
      h("h2", {}, "New allergens"),
      h("p", {}, "When a product’s newer label lists one of the nine major US allergens and the label before didn’t mention it, we say “now lists”. In a test judged by AI, 93 of 100 of these alerts were right. The rules had been corrected after three earlier rounds, so that may be a little optimistic. Allergens that were already hinted at, like “may contain milk”, are left out."),
      h("h2", {}, "Search"),
      h("p", {}, "Products sold only to schools and restaurants are listed last. If a word looks misspelled, we search for the closest common one and say so. In 60 test searches, the first result was the right kind of product in 55."),
      h("h2", {}, "Scanner and saved products"),
      h("p", {}, "The scanner reads the barcode on your device, and the camera picture never leaves it. Saved products stay in your browser. The site can’t send you messages, so open My products to see what’s new."),
      h("h2", {}, "Brands"),
      h("p", {}, "Brands with 20 or more products have a page. Two brands are only compared within one category, because a candy brand would always lose to a vegetable brand."),
      h("h2", {}, "How changes are found"),
      h("p", {}, "A program splits each label into ingredients and ignores differences in capitals, punctuation, spelling and order. What’s left counts as a change."),
      h("h3", {}, "How often it is right"),
      h("p", {}, "On 200 changes set aside for testing, about 8 in 10 of those it flagged were real, and it caught 97% of the real ones. Those 200 were USDA labels checked by AI, not by a person. SmartLabel changes were not part of that test and may be right less often. The before and after labels are always shown so you can judge."),
      h("h2", {}, "Limits"),
      h("ul", {},
        h("li", {}, "Dates are when USDA first showed a label, or when the brand last updated its SmartLabel page. The recipe may have changed earlier."),
        h("li", {}, "Many products have no recent record. Each product page shows the date of the newest one."),
        h("li", {}, "Companies sometimes reuse a barcode for a different product."),
        h("li", {}, "Label text can contain typing mistakes made before it reached USDA."),
        h("li", {}, "The share of fruit, vegetables and whole grains is estimated from the order of the ingredients."),
        h("li", {}, "This is general guidance, not allergy or medical advice. Always read the package.")))];
  },

  async missing(text = "That page doesn’t exist.") {
    return ["Not found", h("h1", {}, "Nothing here"), h("p", {}, text), h("p", {}, h("a", { href: "#/" }, "Go to the home page"))];
  },
};
let visit = 0;

async function show(event) {
  const id = ++visit;
  const [page = "home", ...rest] = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  let arg = rest.join("/");
  try { arg = decodeURIComponent(arg); } catch { /* keep it as typed */ }
  if (page === "main") return; // the skip link
  if (page !== "search" && document.activeElement !== box) box.value = "";
  if (page === "search" && document.activeElement !== box) box.value = arg;
  const part = LISTS.some(([p]) => p === page) ? "newest" : page === "brand" ? "brands" : page; // the menu link it belongs to
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === `#/${part}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  try {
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
const cartCount = () => {
  const count = cart().length, link = document.querySelector("#cart-link");
  link.textContent = count ? `Cart (${count})` : "Cart";
};
addEventListener("cart", cartCount);
cartCount();
let counting = 0;
const mineCount = async () => {
  const mine = ++counting, count = saved().length, link = document.querySelector("#mine-link");
  link.textContent = count ? `My products (${count})` : "My products";
  const fresh = count ? await newCount() : 0;
  if (mine === counting && fresh) link.textContent = `My products (${fresh} new)`;
};
addEventListener("cart", () => mineCount().catch(console.error));
mineCount().catch(console.error);
document.querySelector("#scan").addEventListener("click", () => openScanner(async code => {
  if (await numberOf(code) === null) return `No product with barcode ${code.replace(/^0(?=\d{12}$)/, "")} in our data. Try another, or search by name.`;
  location.hash = `#/product/${code.replace(/^0+/, "")}`;
}));
addEventListener("hashchange", show);
show();
