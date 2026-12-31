import assert from "node:assert/strict";
import { test } from "node:test";

globalThis.addEventListener ??= () => {}; // store.js listens for changes from other tabs
const { addUp, shared } = await import("../site/brands.js");
const { check } = await import("../site/diet.js");
const { current, news } = await import("../site/mine.js");
const { fullUpc, productCode } = await import("../site/scan.js");

test("short barcodes are written out", () => {
  // Pairs from the UPC-E rules in the GS1 specification.
  assert.equal(fullUpc("04252614"), "042100005264");
  assert.equal(fullUpc("425261"), "042100005264");
  assert.equal(fullUpc("01234531"), "012300000451");
  assert.equal(productCode("upc_e", "04252614"), "042100005264");
  assert.equal(productCode("UPCE", "04252614"), "042100005264");
  assert.equal(productCode("ean_8", "96385074"), "96385074");
  assert.equal(productCode("qr_code", "https://example.com"), null);
});

test("only what is new since the last visit is marked", () => {
  const status = { products: { 1: [0, 1] }, brands: {}, recalls: [{ open: true, url: "a" }, { open: false, url: "b" }] };
  const now = current(status, { code: "1", brand: "X" }, [{ seen: "2025-01-01" }]);
  assert.deepEqual(now, { recalls: ["a"], change: "2025-01-01" });
  assert.deepEqual(news(now, now), { recall: false, change: false });
  assert.deepEqual(news({ recalls: [], change: "2024-01-01" }, now), { recall: true, change: true });
  assert.deepEqual(news({ recalls: [], change: null }, current(null, { code: "1", brand: "X" })), { recall: false, change: false });
});

test("brands are compared in categories both sell", () => {
  assert.deepEqual(shared([[3, 50], [1, 9], [2, 4]], [[1, 20], [3, 5]]), [1, 3]);
  assert.deepEqual(addUp([[3, 50, 1], [1, 9, 2]], ["products", "graded"]), { products: 59, graded: 3 });
});

test("a note about shared equipment never hides an ingredient", () => {
  const status = (label, need) => check({ label, name: "", verified: "2025-01-01" }, [need], null).status;
  assert.equal(status("SEEDS (ROASTED IN SAME FACILITY AS PEANUTS), WHEAT GLUTEN", "wheat"), "conflict");
  assert.equal(status("SALT, OIL (MAY CONTAIN SOYBEAN, PALM)", "soy"), "unclear");
  assert.equal(status("SUGAR. MAY CONTAIN NUTS.", "treenut"), "unclear");
  assert.equal(status("FREE OF PRESERVATIVES, MILK, SUGAR", "milk"), "conflict");
});
