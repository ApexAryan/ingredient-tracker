// Writes a small page for every brand and for products with a recent label, a grade and a photo:
//   node ingredient_tracker/pages.mjs
// They work without JavaScript, so a shared link shows a proper title and search engines can read them. The text comes
// from the same code as the app. Recalls change daily and these pages don't, so they only link to the live check.
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { explain, facts, summary, unit } from "../site/health.js";
import { brandPath, hasPage, productPath } from "../site/links.js";
import { day, ingredientName } from "../site/text.js";

export const HOME = "https://aryanchaubey.com/ingredient-tracker/";
const n = x => x.toLocaleString("en-US"), many = (x, one) => `${n(x)} ${one}${x === 1 ? "" : "s"}`;
const percent = (part, all) => all ? `${Math.round(100 * part / all)}%` : "–";
export const esc = text => String(text ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const cut = (text, most) => text.length <= most ? text : `${text.slice(0, most).replace(/\s+\S*$/, "")}…`;

/** body is HTML. Everything else is plain text. */
export const page = ({ title, about, path, body }) => `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} | Ingredient Tracker</title>
<meta name="description" content="${esc(about)}">
<link rel="canonical" href="${HOME}${path}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Ingredient Tracker">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(about)}">
<meta property="og:url" content="${HOME}${path}">
<meta name="twitter:card" content="summary">
<link rel="stylesheet" href="../style.css">
</head>
<body>
<header><div class="wrap bar"><a class="mark" href="../">Ingredient Tracker</a>
<nav aria-label="Pages"><a href="../#/recalls">Recalls</a><a href="../#/newest">Label changes</a><a href="../#/brands">Brands</a><a href="../#/about">About</a></nav></div></header>
<main class="wrap">
${body}
</main>
<footer class="wrap"><p>Data from <a href="https://fdc.nal.usda.gov/">USDA FoodData Central</a> and <a href="https://world.openfoodfacts.org/">Open Food Facts</a>. General guidance, not allergy or medical advice: always read the package in your hand.</p></footer>
</body>
</html>
`;

const badge = grade => `<span class="grade big g${grade}"><span class="hidden">Health grade </span>${grade}</span>`;
const reasons = (title, list, cls) => list.length ? `<div><h3>${title}</h3><ul class="reasons ${cls}">${list.slice(0, 4).map(r => `<li><b>${esc(r.title)}</b> ${esc(r.text)}</li>`).join("")}</ul></div>` : "";
const names = list => esc(list.map(ingredientName).join(", "));

/** p is a product from items/, with its number. changes are its label changes, newest first. */
export function productPage(p, s, changes, brandKnown) {
  const { against, for: good } = explain(p, s), app = `../#/product/${p.code}`, brand = esc(p.brand), last = changes[0];
  const title = p.brand && !p.name.toLowerCase().includes(p.brand.toLowerCase()) ? `${p.name} by ${p.brand}` : p.name;
  const photo = p.photo.startsWith("https://") ? null : `https://images.openfoodfacts.org/images/products/${p.code.padStart(13, "0").replace(/^(...)(...)(...)/, "$1/$2/$3/")}/${p.photo}.400.jpg`;
  const said = last && [last.removed.length && `Removed: ${names(last.removed)}.`, last.added.length && `Added: ${names(last.added)}.`, last.organic.length && `No longer organic: ${names(last.organic)}.`].filter(Boolean).join(" ");
  return page({
    title, path: productPath(p.code),
    about: cut(`Health grade ${p.grade}. ${summary(p, s)} ${last ? "Its ingredients have changed. " : ""}See the ingredients, label changes and healthier swaps.`, 200),
    body: `<div class="top"><div class="stack"><h1>${esc(p.name)}</h1>
<p class="meta">${brandKnown ? `<a href="../${brandKnown}">${brand}</a>` : brand} · ${[s.categories[p.category], p.weight, `Barcode ${p.code}`].filter(Boolean).map(esc).join(" · ")}</p>
<p><a class="button" href="${app}">See healthier swaps and check your diet</a></p></div>${photo ? `
<figure class="photo"><img src="${esc(photo)}" alt="Package of ${esc(p.name)}" referrerpolicy="no-referrer" loading="lazy"><figcaption class="meta">Photo by <a href="https://world.openfoodfacts.org/product/${p.code.padStart(13, "0")}">Open Food Facts</a> volunteers, <a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA</a>. It may show an older package.</figcaption></figure>` : ""}</div>
<p class="warn">Recalls change daily and are not shown here. <a href="${app}">Check this product for recalls</a></p>
<section class="panel"><h2>Health grade</h2><div class="verdict">${badge(p.grade)}<p>${esc(summary(p, s))}</p></div>
<div class="two">${reasons("What counts against it", against, "bad")}${reasons("What counts for it", good, "good")}</div>
<p class="meta">Our own calculation per ${unit(p)}, based on the Nutri-Score formula. <a href="../#/about">How the grade works</a></p></section>
<section class="stack"><h2>Ingredients</h2><p class="label">${esc(p.label || "USDA’s record has no ingredient list.")}</p>
<p class="meta">From USDA’s newest record of this label, ${day(p.verified)}.${p.page ? ` The brand’s SmartLabel page has a newer label, dated ${day(p.page[0])}. <a href="${esc(p.page[1])}">See it there</a>` : ""}</p></section>
<section class="stack"><h2>How the label changed</h2>${last ? `<p>New label first seen ${day(last.seen)}. ${said || "The wording changed."}</p>
<p><a href="${app}">See ${changes.length > 1 ? `all ${changes.length} changes` : "both labels"}</a></p>` : "<p>We found no ingredient change in USDA’s records.</p>"}</section>` });
}

/** b: { key, name, products, category, categories, best, worst }. link gives the address and name of a product number. */
export function brandPage(b, counts, minGraded, s, link) {
  const t = Object.fromEntries(counts.map((name, i) => [name, b.categories.reduce((sum, r) => sum + r[i + 1], 0)])), good = t.grade_a + t.grade_b;
  const graded = t.graded >= minGraded, app = `../#/brand/${encodeURIComponent(b.key)}`;
  const list = (title, numbers) => numbers?.length ? `<div><h2>${title}</h2><ul class="rows">${numbers.map(link).map(([to, name, grade]) => `<li><a href="${to}">${esc(name)}</a> <span class="meta">Grade ${grade}</span></li>`).join("")}</ul></div>` : "";
  const line = (name, value) => `<tr><th scope="row">${name}</th><td>${value}</td></tr>`;
  return page({
    title: `${b.name}: health grades and ingredient changes`, path: brandPath(b.key),
    about: `${graded ? `${percent(good, t.graded)} of ${b.name}’s ${n(t.graded)} graded products get an A or B. ` : ""}${n(t.changed_products)} of its ${n(t.products)} products changed their ingredients.`,
    body: `<h1>${esc(b.name)}</h1>
<p class="meta">${many(t.products, "product")}, most in ${esc(s.categories[b.category])}</p>
<p><a class="button" href="${app}">Compare with other brands and see open recalls</a></p>${t.recent_labels / t.products < 0.5 ? `
<p class="note">${t.recent_labels / t.products < 0.005 ? "Almost none" : `Only ${percent(t.recent_labels, t.products)}`} of its labels here are from 2024 or later, so today’s products may differ.</p>` : ""}
<section class="facts"><h2>In numbers</h2><table><tbody>${line("Products", n(t.products))}${line("Graded A or B", graded ? `${percent(good, t.graded)} of ${n(t.graded)}` : "Too few graded")}${line("Changed their ingredients", n(t.changed_products))}${line("List an artificial dye", n(t.has_dye_now))}${line("Dropped artificial dyes", n(t.dropped_dyes))}</tbody></table></section>
<p class="meta">What a brand sells decides most of its grade, so compare brands within one category.</p>
<section class="two">${list("Best graded", b.best)}${list("Worst graded", b.worst)}</section>` });
}

export const sitemap = paths => `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${paths.map(([p, date]) => `<url><loc>${HOME}${p}</loc>${date ? `<lastmod>${date}</lastmod>` : ""}</url>`).join("\n")}\n</urlset>\n`;

function main(site) {
  const load = path => JSON.parse(readFileSync(new URL(`data/${path}.json`, site), "utf8")), s = load("summary"), index = load("brands");
  const key = text => (text ?? "").toUpperCase().replace(/['’]/g, "").replace(/[^A-Z0-9%&]+/g, " ").trim(); // brandKey in site/recalls.js
  const brands = index.brands.map(([k, name, , category], i) => ({ key: k, name, category, i })), known = new Map(brands.map(b => [b.key, brandPath(b.key)]));
  const items = new Map(), changes = new Map(), pages = [];
  const item = at => {
    const file = Math.floor(at / s.perItems);
    if (!items.has(file)) items.set(file, load(`items/${file}`));
    return { ...items.get(file)[at % s.perItems], number: at };
  };
  const write = (path, text, date) => { writeFileSync(new URL(path, site), text); pages.push([path, date]); };
  for (const folder of ["p/", "brand/"]) { rmSync(new URL(folder, site), { recursive: true, force: true }); mkdirSync(new URL(folder, site)); }
  pages.push(["", s.updated]);

  for (let at = 0; at < s.recent; at++) {
    const p = item(at);
    if (!hasPage(p, s)) continue;
    if (p.changes !== undefined && !changes.has(p.changes)) changes.set(p.changes, load(`changes/${p.changes}`));
    write(productPath(p.code), productPage(p, s, p.changes === undefined ? [] : changes.get(p.changes)[p.code], known.get(key(p.brand))), p.verified);
  }
  const products = pages.length - 1, link = at => { const p = item(at); return [hasPage(p, s) ? `../${productPath(p.code)}` : `../#/product/${p.code}`, p.name, p.grade]; };
  const parts = new Map(readdirSync(new URL("data/brands/", site)).map(f => [parseInt(f), load(`brands/${parseInt(f)}`)])), used = new Set();
  for (const b of brands) {
    const path = brandPath(b.key);
    if (used.has(path)) continue; // "Light & Fit" and "Light and Fit": the one with more products is first
    used.add(path);
    write(path, brandPage({ ...b, ...parts.get(Math.floor(b.i / index.perFile))[b.key] }, index.counts, index.minGraded, s, link), s.updated);
  }
  writeFileSync(new URL("sitemap.xml", site), sitemap(pages));
  console.log(`pages: ${n(products)} products and ${n(used.size)} brands`);
}

if (process.argv[1] === new URL(import.meta.url).pathname) main(new URL("../site/", import.meta.url));
