import assert from "node:assert/strict";
import { test } from "node:test";
import { brandPage, esc, productPage, sitemap } from "../ingredient_tracker/pages.mjs";
import { brandPath, hasPage } from "../site/links.js";

const s = { recent: 100, categories: ["Cereal"], points: ["sugar", "fiber"], facts: ["kcal", "protein", "carbs", "fat", "saturated_fat", "fiber", "sugar", "added_sugar", "sodium_mg"], additives: [] };
const rings = { number: 5, code: "16000196131", name: 'Fruit <Rings> & "More"', brand: "M&M'S", category: 0, grade: "D", photo: "front_en.5", verified: "2026-10-22", label: "SUGAR, OATS <b>",
  points: [9, -0.5], facts: [380, 5, 85, 3, 0.5, 2, 38, 37, 400] };
const change = { seen: "2026-10-22", removed: ["RED 40"], added: [], organic: [] };

test("only current, graded products with a photo have a page", () => {
  assert.ok(hasPage(rings, s));
  for (const lacks of [{ grade: undefined }, { photo: undefined }, { number: 100 }]) assert.ok(!hasPage({ ...rings, ...lacks }, s));
});

test("a product page has its text without JavaScript and never clears a product of recalls", () => {
  const html = productPage(rings, s, [change], brandPath("M&MS"));
  for (const part of ["<title>Fruit &lt;Rings&gt; &amp; &quot;More&quot; by M&amp;M'S | Ingredient Tracker</title>", "38 g per 100 g, 37 g of it added.", "SUGAR, OATS &lt;b&gt;", "Removed: Red 40.",
    'href="https://aryanchaubey.com/ingredient-tracker/p/16000196131.html"', 'href="../brand/m-and-ms.html"', "Recalls change daily and are not shown here", "../#/product/16000196131"]) assert.ok(html.includes(part), part);
  assert.ok(!/<Rings>|<script|undefined|NaN|no recall/i.test(html));
  assert.match(productPage(rings, s, []), /found no ingredient change/);
});

test("a brand page adds up its categories", () => {
  const counts = ["products", "recent_labels", "graded", "grade_a", "grade_b", "changed_products", "has_dye_now", "dropped_dyes"];
  const b = { key: "M&MS", name: "M&M's", category: 0, categories: [[0, 30, 1, 20, 1, 4, 6, 9, 2], [0, 10, 0, 0, 0, 0, 0, 0, 0]], best: [5] };
  const html = brandPage(b, counts, 5, s, () => ["../p/1.html", "Plain", "B"]);
  for (const part of ["40 products", "25% of 20", "Only 3% of its labels", "Best graded", "#/brand/M%26MS"]) assert.ok(html.includes(part), part);
  assert.ok(!html.includes("Worst graded"));
});

test("addresses and the sitemap", () => {
  assert.equal(brandPath("100% PURE"), "brand/100-percent-pure.html");
  assert.equal(esc(null), "");
  assert.match(sitemap([["", "2026-10-22"], ["p/1.html"]]), /<loc>https:\/\/aryanchaubey.com\/ingredient-tracker\/<\/loc><lastmod>2026-10-22<\/lastmod>[^]*p\/1.html<\/loc><\/url>/);
});
