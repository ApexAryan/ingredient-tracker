// Run with: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { compare, explain, highlight, summary } from "../site/health.js";
import { matches, searchWords } from "../site/text.js";

const settings = {
  points: ["calories", "sugar", "saturated_fat", "salt", "sweetener", "additives", "fiber", "protein", "produce", "whole_grain"],
  facts: ["kcal", "protein", "carbs", "fat", "saturated_fat", "fiber", "sugar", "added_sugar", "sodium_mg"],
  additives: [{ name: "artificial dye", pattern: "\\b(?:RED|YELLOW)\\s*(?:40|[1-6])\\b" }, { name: "preservative", pattern: "\\bBHT\\b" }],
};
const rings = { label: "Sugar, Whole Grain Corn Flour, High Fructose Corn Syrup, Salt, Red 40.", grade: "D", points: [4, 11.4, 0.2, 5, 0, 1, -1, 0, 0, -0.8],
  facts: [380, 5, 85, 3, 0.5, 3.2, 38, 36, 480], additives: [0] };
const oats = { label: "Rolled oats", grade: "A", points: [4, 0, 0.3, 0, 0, 0, -5, -5, 0, -3], facts: [380, 13, 68, 6, 1, 10, 1, 0, 0], additives: [] };
const marked = (item, type) => highlight(item, settings).filter(p => p.type === type).map(p => p.text);

test("the biggest reason comes first", () => {
  const { against, for: good } = explain(rings, settings);
  assert.deepEqual(against.map(x => x.key), ["sugar", "salt", "calories", "additives", "saturated_fat"]);
  assert.deepEqual(good.map(x => x.key), ["fiber", "whole_grain"]);
  assert.equal(against[0].title, "Very high in sugar");
  assert.match(against[0].text, /38 g per 100 g, 36 g of it added/);
});

test("the summary names the main reasons", () => {
  assert.equal(summary(rings, settings), "Very high in sugar and some sodium, partly made up for by its fiber.");
  assert.match(summary(oats, settings), /fiber and protein/);
});

test("only ingredients that counted are marked, and no text is lost", () => {
  assert.deepEqual(marked(rings, "sugar"), ["Sugar", "High Fructose Corn Syrup"]);
  assert.deepEqual(marked(rings, "additive"), ["Red 40"]);
  assert.deepEqual(marked(rings, "salt"), ["Salt"]);
  assert.deepEqual(marked(rings, "grain"), ["Whole Grain Corn Flour"]);
  assert.equal(highlight(rings, settings).map(p => p.text).join(""), rings.label);
  assert.deepEqual(marked({ ...rings, points: rings.points.map(() => 0) }, "sugar"), []);
});

test("a swap shows what is worse too", () => {
  const { better, worse } = compare(rings, { ...oats, facts: [380, 13, 68, 6, 3, 10, 1, 0, 0] }, settings);
  assert.deepEqual(better, ["37 g less sugar", "480 mg less sodium", "6.8 g more fiber", "8 g more protein", "no artificial dye"]);
  assert.deepEqual(worse, ["2.5 g more saturated fat"]);
});

test("search finds products that have every word, whole words first", () => {
  assert.deepEqual(searchWords("Lay’s Jalapeño & the CHIPS", ["the"]), ["lays", "jalapeno", "chips"]);
  const lime = { lime: [2, 3, 4] }, chip = { chip: [5], chips: [1, 1], chipotle: [9] }; // lime 2 5 9, chip 5, chips 1 2, chipotle 9
  assert.deepEqual(matches(["lime", "chips"], [lime, chip]), [2, 5]);
  assert.deepEqual(matches(["lime", "chip"], [lime, chip]), [2, 5, 9]);
  assert.deepEqual(matches(["lime", "salsa"], [lime, {}]), []);
});
