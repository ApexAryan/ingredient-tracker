// Run with: node --test tests/site.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { day, diff, ingredientName } from "../site/text.js";

const changed = parts => parts.filter(p => p.changed).map(p => p.text);
const whole = parts => parts.map(p => p.text).join(" ");

test("only real wording differences are marked", () => {
  const [before, after] = diff("SUGAR, SALT, RED 40.", "Sugar, Salt, Turmeric.");
  assert.deepEqual(changed(before), ["RED 40."]);
  assert.deepEqual(changed(after), ["Turmeric."]);
});

test("capitals, punctuation and plurals are not marked", () => {
  const [before, after] = diff("SUGAR (CANE), CUCUMBERS, SALT .", "Sugar [Cane]; Cucumber, salt");
  assert.deepEqual([changed(before), changed(after)], [[], []]);
});

test("no words are lost, whatever the labels say", () => {
  for (const [a, b] of [["", "SALT"], ["SALT", ""], ["A B C D", "D C B A"], ["<b>X</b> & Y", "Y , Z"]]) {
    const [before, after] = diff(a, b);
    assert.equal(whole(before), a);
    assert.equal(whole(after), b);
  }
});

test("ingredient names are readable", () => {
  assert.equal(ingredientName("RED 40"), "Red 40");
  assert.equal(ingredientName("VITAMIN B12"), "Vitamin B12");
  assert.equal(ingredientName("SUNFLOWER WITH TBHQ"), "Sunflower with TBHQ");
});

test("dates do not shift with the time zone", () => assert.equal(day("2026-08-01"), "Aug 1, 2026"));
