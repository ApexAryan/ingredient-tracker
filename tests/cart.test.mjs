// Run with: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { assess, daily, nutrition, sources, suggest, targets, totals } from "../site/cart.js";

const person = { age: 30, sex: "female", kg: 60, cm: 165, activity: "low", people: 1, days: 1 };
const near = (a, b, by = 0.01) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b}`);
const facts = (kcal, protein, carbs, fat, more = {}) => ({ kcal, protein, carbs, fat, saturated_fat: 0, fiber: 0, sugar: 0, added_sugar: 0, sodium_mg: 0, ...more });
const pasta = { name: "Pasta", size: 454, count: 1, facts: facts(357, 7, 75, 1.5, { fiber: 3 }), label: "SEMOLINA" };
const FOODS = [
  { name: "Lentils", facts: facts(343, 25, 60, 1, { fiber: 20 }), grams: 454, package: "1 lb bag", daily: 60, label: "LENTILS" },
  { name: "White rice", facts: facts(356, 6.7, 80, 0, { fiber: 1 }), grams: 907, package: "2 lb bag", daily: 90, label: "RICE" },
  { name: "Eggs", facts: facts(140, 12, 0, 10, { saturated_fat: 3, sodium_mg: 140 }), grams: 600, package: "carton of 12", daily: 100, label: "EGGS" },
];

test("daily needs, worked out by hand", () => {
  // 10*60 + 6.25*165 - 5*30 - 161 = 1320.25, times 1.2 = 1584.3, rounded to 1580
  const { general, needs } = daily(person);
  assert.equal(general, false);
  assert.equal(needs.kcal.aim, 1580);
  near(needs.protein.min, 72); near(needs.fiber.min, 22.12); near(needs.saturated_fat.max, 17.56); near(needs.carbs.max, 256.75);
  assert.equal(needs.sodium_mg.max, 2300);
  assert.equal(daily({ ...person, sex: "male" }).needs.kcal.aim, 1780); // 1486.25 * 1.2 = 1783.5
});

test("minors, pregnancy and missing answers use the label values", () => {
  for (const p of [{ ...person, age: 16 }, { ...person, pregnant: true }, { ...person, kg: null }, {}]) {
    const { general, needs } = daily(p);
    assert.deepEqual([general, needs.kcal.aim, needs.protein.min, needs.fiber.min], [true, 2000, 50, 28]);
  }
});

test("needs grow with days and people", () => {
  for (const [days, people, times] of [[1, 1, 1], [7, 1, 7], [14, 1, 14], [30, 1, 30], [7, 4, 28]]) {
    const t = targets({ ...person, days, people });
    assert.equal(t.times, times); near(t.needs.protein.min, 72 * times, 0.1); near(t.needs.sodium_mg.max, 2300 * times);
  }
});

test("a cart is added up by package size, count and how much is used", () => {
  const oil = { size: 500, count: 1, used: 0.25, facts: facts(800, 0, 0, 93), label: "OLIVE OIL" };
  const t = totals([{ ...pasta, count: 2 }, oil]);
  near(t.kcal, 357 * 9.08 + 1000); near(t.protein, 63.56); near(t.fat, 13.62 + 116.25);
  assert.equal(nutrition({ ...pasta, size: null }), null);
  near(totals([{ ...pasta, size: null }]).kcal, 0);
});

test("a cart of only pasta is short on protein and heavy on carbs", () => {
  const target = targets({ ...person, days: 7 }), have = totals([{ ...pasta, count: 5 }]);
  const state = Object.fromEntries(assess(have, target).map(x => [x.key, x.state]));
  assert.equal(state.protein, "low"); assert.equal(state.carbs, "pace"); assert.equal(state.sodium_mg, "ok");
});

test("suggestions close the gap and never push past a limit", () => {
  const target = targets({ ...person, days: 7 }), names = (packs, foods = FOODS) => suggest(totals([{ ...pasta, count: packs }]), target, foods)[0]?.foods.map(f => f.food.name);
  const [first] = suggest(totals([{ ...pasta, count: 4 }]), target, FOODS);
  assert.equal(first.key, "protein");
  near(first.short, 504 - 127.1, 0.1);
  assert.deepEqual(new Set(names(4)), new Set(["Eggs", "Lentils"])); // rice has too little protein to be worth it
  assert.deepEqual(names(5), ["Eggs"]); // one more pack, and lentils would bring too many carbs
  for (const { food, packs, used } of first.foods) {
    const after = totals([{ ...pasta, count: 4 }, { size: food.grams, count: packs, used, facts: food.facts, label: food.label }]);
    for (const [k, { max }] of Object.entries(target.needs)) assert.ok(!max || after[k] <= max, `${food.name} pushes ${k} too high`);
  }
  assert.deepEqual(names(4, FOODS.filter(f => f.name !== "Eggs")), ["Lentils"]);
});

test("nothing high in carbs is suggested when carbs are already too high", () => {
  const target = targets({ ...person, days: 7 }), have = totals([{ ...pasta, count: 7 }]);
  assert.equal(assess(have, target).find(x => x.key === "carbs").state, "high");
  assert.deepEqual(suggest(have, target, FOODS)[0].foods.map(f => f.food.name), ["Eggs"]);
});

test("a cart on target gets no suggestions", () => {
  const target = targets(person);
  const { needs } = target, have = { kcal: 1580, protein: 80, carbs: 200, fat: 50, fiber: 25, saturated_fat: 10, added_sugar: 10, sodium_mg: 1500 };
  assert.ok(needs); assert.deepEqual(suggest(have, target, FOODS), []);
  assert.ok(assess(have, target).every(x => x.state === "ok"));
});

test("the largest source comes first", () => {
  const soup = { size: 300, count: 4, facts: facts(40, 2, 6, 1, { sodium_mg: 350 }), label: "WATER, SALT" };
  const [top] = sources([{ ...pasta, facts: { ...pasta.facts, sodium_mg: 5 } }, soup], "sodium_mg");
  assert.equal(top.entry, soup); near(top.value, 4200); assert.ok(top.share > 0.99);
});
