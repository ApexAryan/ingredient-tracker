// Run with: node --test tests/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { addedSugar, ALLERGENS, check, DIETS } from "../site/diet.js";

const status = (need, label, more = {}) => check({ label, name: "", verified: "2024-05-01", ...more }, [need], more.facts).status;
const cases = {
  "words that only look like a problem": [
    ["milk", "WATER, COCONUT MILK, COCOA BUTTER, PEANUT BUTTER, CREAM OF TARTAR, SALT", "clear"],
    ["milk", "ALMONDMILK (WATER, ALMONDS), SUNFLOWER LECITHIN", "clear"],
    ["wheat", "BUCKWHEAT, RICE FLOUR, CORN FLOUR", "clear"], ["gluten", "BUCKWHEAT FLOUR, MALTODEXTRIN, MALTITOL", "clear"],
    ["egg", "EGGPLANT, OLIVE OIL", "clear"], ["treenut", "WATER CHESTNUTS, WATER", "clear"], ["treenut", "NUTMEG, COCONUT", "clear"],
    ["alcohol", "RED WINE VINEGAR, SUGAR ALCOHOLS, CHOCOLATE LIQUOR", "clear"], ["alcohol", "CARBONATED WATER, ROOT BEER FLAVOR", "clear"],
    ["pork", "TURKEY BACON (TURKEY, SALT)", "clear"], ["pork", "GRAHAM FLOUR", "clear"],
    ["vegetarian", "OYSTER MUSHROOMS, PLANT-BASED CHICKEN (SOY PROTEIN)", "clear"], ["vegan", "HONEYDEW MELON, VEGAN BUTTER", "clear"],
    ["milk", "PEA PROTEIN. DAIRY-FREE. CONTAINS NO MILK OR EGGS.", "clear"], ["peanut", "PEAS, SALT", "clear"],
  ],
  "real conflicts": [
    ["milk", "SUGAR, SODIUM CASEINATE", "conflict"], ["milk", "WHEY POWDER", "conflict"], ["milk", "ENRICHED FLOUR. CONTAINS: MILK, WHEAT.", "conflict"],
    ["vegetarian", "SUGAR, KOSHER GELATIN", "conflict"], ["vegetarian", "BEANS, CHICKEN BROTH", "conflict"], ["vegan", "OATS, HONEY", "conflict"], ["vegan", "EGG WHITES", "conflict"],
    ["gluten", "BARLEY MALT EXTRACT", "conflict"], ["gluten", "ENRICHED FLOUR (WHEAT FLOUR, NIACIN)", "conflict"], ["wheat", "SEMOLINA", "conflict"],
    ["pork", "PINTO BEANS, LARD", "conflict"], ["halal", "PORK, SALT", "conflict"], ["halal", "BEEF, RED WINE", "conflict"], ["kosher", "SHRIMP", "conflict"], ["kosher", "BEEF, CHEDDAR CHEESE", "conflict"],
    ["fish", "ANCHOVIES", "conflict"], ["shellfish", "CRAB MEAT", "conflict"], ["treenut", "ALMONDS", "conflict"], ["peanut", "PEANUT OIL", "conflict"],
    ["milk", "MADE WITHOUT ARTIFICIAL FLAVORS, MILK, SUGAR", "conflict"], ["milk", "TOMATOES PROCESSED IN WATER, CHEESE", "conflict"],
    ["soy", "SOY LECITHIN", "conflict"], ["sesame", "TAHINI", "conflict"], ["alcohol", "TOMATOES, WHITE WINE", "conflict"],
  ],
  "things a label cannot settle": [
    ["pork", "SUGAR, GELATIN", "unclear"], ["halal", "CHICKEN, SALT", "unclear"], ["kosher", "SUGAR, GELATIN", "unclear"], ["vegetarian", "MILK, SALT, ENZYMES", "unclear"],
    ["soy", "CORN, SOYBEAN OIL, SALT", "unclear"], ["gluten", "ROLLED OATS", "unclear"], ["peanut", "SUGAR, SALT. MAY CONTAIN PEANUTS.", "unclear"],
    ["milk", "CORN. MADE IN A FACILITY THAT ALSO PROCESSES MILK.", "unclear"], ["milk", "", "unclear"],
    ["vegetarian", "FLOUR, MAY CONTAIN ONE OR MORE OF THE FOLLOWING: LARD, PALM OIL", "unclear"],
  ],
};
for (const [name, list] of Object.entries(cases)) test(name, () => {
  for (const [need, label, want] of list) assert.equal(status(need, label), want, `${need}: ${label}`);
});

test("sesame may be hidden on labels from before 2023", () => {
  assert.equal(status("sesame", "SALT, SPICES", { verified: "2021-03-01" }), "unclear");
  assert.equal(status("sesame", "SALT, SPICES", { verified: "2024-03-01" }), "clear");
});

test("a product with no list is judged by its name only when the name is a conflict", () => {
  assert.equal(status("vegetarian", undefined, { name: "BEEF RIBEYE" }), "conflict");
  assert.equal(status("vegetarian", undefined, { name: "BANANAS" }), "unclear");
});

test("meat is recognized by its name when the list only has what was added", () => {
  const bacon = { name: "THICK SLICED BACON" };
  for (const need of ["pork", "vegetarian", "vegan", "halal", "kosher"]) assert.equal(status(need, "CURED WITH WATER, SALT, SODIUM NITRITE", bacon), "conflict", need);
  assert.equal(status("pork", "POPCORN, SUGAR, SALT", { name: "MAPLE BACON POPCORN" }), "unclear");
  assert.equal(status("milk", "CUCUMBERS, VINEGAR", { name: "BREAD & BUTTER PICKLES" }), "clear");
  assert.equal(status("milk", "PEANUTS, SALT", { name: "CREAMY PEANUT BUTTER" }), "clear");
});

test("sodium and sugar are judged by the serving", () => {
  const facts = { sodium_mg: 1000, sugar: 40, added_sugar: null };
  assert.equal(status("sodium", "SALT", { facts, serving: [30, "g"] }), "clear"); // 300 mg
  assert.equal(status("sodium", "SALT", { facts, serving: [50, "g"] }), "conflict"); // 500 mg
  assert.equal(status("sugar", "SUGAR", { facts, serving: [30, "g"] }), "conflict"); // 12 g
  assert.equal(addedSugar(facts, "RAISINS"), 0);
  assert.equal(addedSugar({ ...facts, added_sugar: 5 }, "SUGAR"), 5);
});

test("every need can be checked, and the worst one decides", () => {
  const found = check({ label: "SUGAR, GELATIN, MILK", verified: "2024-01-01" }, [...DIETS, ...ALLERGENS], { sodium_mg: 0, sugar: 0, added_sugar: 0 });
  assert.equal(found.status, "conflict");
  assert.deepEqual(found.certify, ["halal", "kosher"]);
});
