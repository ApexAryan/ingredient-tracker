import assert from "node:assert/strict";
import { test } from "node:test";
import { usdaFood } from "../site/diet.js";
import { brandKey, daysOld, lateText, pick, recallsFor, recallStatus, related } from "../site/recalls.js";

const status = { recalls: [{ id: "a", open: true }, { id: "b", open: false }, { id: "c", open: true }], products: { 111: [0, 1] }, brands: { AMYS: [2] } };
const ids = found => Object.fromEntries(Object.entries(found).map(([k, list]) => [k, list.map(r => r.id).join()]));

test("a product's recalls are found by barcode, and its brand's by name", () => {
  assert.deepEqual(ids(recallsFor(status, { code: "111", brand: "Other" })), { open: "a", past: "b", brand: "" });
  assert.deepEqual(ids(recallsFor(status, { code: "222", brand: "Amy’s" })), { open: "", past: "", brand: "c" });
  assert.deepEqual(ids(recallsFor(status, { code: "constructor", brand: "Constructor" })), { open: "", past: "", brand: "" });
});
test("a product with no result to check is not called recalled or clear", () => assert.deepEqual(recallsFor(null, { code: "111" }), { open: [], past: [], brand: [] }));
test("a brand's notice is opened when it could be about this product", () => {
  const cereal = { product: "Cereal" }, berries = { product: "Organic Frozen Berry Blend" };
  assert.equal(related({ name: "Honey Oats", kind: "Cereals" }, cereal), true); assert.equal(related({ name: "Organic Frozen Chicken" }, berries), false);
  assert.equal(related({ name: "Mixed berries" }, berries), true);
});
test("brands are written as in Python", () => {
  assert.equal(brandKey("Amy's"), "AMYS"); assert.equal(brandKey("BOWL & BASKET, Inc."), "BOWL & BASKET INC"); assert.equal(brandKey(undefined), "");
});
test("the check's age is counted in whole days", () => {
  assert.equal(daysOld("2026-12-27T08:00+00:00", Date.parse("2026-12-30T07:59Z")), 2);
  assert.equal(daysOld("2026-12-27T08:00+00:00", Date.parse("2026-12-31T08:00Z")), 4);
});
test("an old source is named", () => {
  const now = Date.parse("2026-12-31T12:00Z"), say = (checked, alerts) => lateText({ checked, alerts }, now);
  assert.equal(say("2026-12-31T08:00Z", "2026-12-28T08:00Z"), null);
  assert.match(say("2026-12-31T08:00Z", "2026-12-20T08:00Z"), /early alerts were last read 11 days ago/);
  assert.match(say("2026-12-20T08:00Z", "2026-12-20T08:00Z"), /^Recalls were last checked 11 days ago/);
});
test("the recalls page filters", () => {
  const rows = [["2026-12-16", "Amy’s", "Tofu Wrap", "Milk", null, 1, "u", []], ["2025-01-01", "Lay's", "Chips", "Undeclared milk", 1, 0, "u", ["28400"]]];
  const brands = more => pick(rows, more).map(r => r[1]).join();
  assert.equal(brands({}), "Amy’s"); assert.equal(brands({ open: false }), "Amy’s,Lay's"); assert.equal(brands({ open: false, level: "1" }), "Lay's");
  assert.equal(brands({ open: false, ours: true }), "Lay's"); assert.equal(brands({ open: false, text: "lays milk" }), "Lay's"); assert.equal(brands({ open: false, text: "28400" }), "Lay's");
});
test("foods whose recalls USDA handles", () => {
  for (const yes of ["Chicken nuggets", "Liquid eggs", "PORK, SALT"]) assert.equal(usdaFood(yes), true, yes);
  for (const no of ["Plant-based chicken", "Eggplant dip", "Tomato soup"]) assert.equal(usdaFood(no), false, no);
});

test("a recall server that never answers doesn't hold up the page", async t => {
  const asked = [], real = globalThis.fetch;
  t.after(() => { globalThis.fetch = real; });
  t.mock.method(AbortSignal, "timeout", () => AbortSignal.abort()); // the time is up at once
  globalThis.fetch = (url, { signal } = {}) => {
    asked.push(url);
    if (!url.startsWith("https:")) return Promise.resolve({ ok: true, json: async () => ({ checked: "bundled" }) });
    return new Promise((_, stop) => signal?.aborted ? stop(signal.reason) : undefined);
  };
  assert.deepEqual(await recallStatus(), { checked: "bundled" });
  assert.equal(asked.length, 2);
});
