// How good is search? Runs 60 searches on the real site data: node tests/search/run.mjs [-v]
// Each search has a pattern the first result's name and brand must match and one it must not. Neither was changed after
// seeing results, and 20 of the searches ("test") were not looked at while the order was being improved.
// A product for schools or restaurants, or in a package over 2 kg, is never a right first result.
import { existsSync, readFileSync } from "node:fs";

const root = new URL("../../", import.meta.url), verbose = process.argv.includes("-v");
globalThis.localStorage ??= { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.addEventListener ??= () => {};
globalThis.fetch = async path => {
  const file = new URL(`site/${path}`, root);
  return existsSync(file) ? new Response(readFileSync(file)) : new Response("", { status: 404 });
};
const { find, row } = await import("../../site/catalog.js");
const kitchen = new Set(JSON.parse(readFileSync(new URL("data/food_service.json", root), "utf8"))); // written by: make search-test

const GRAMS = { kg: 1000, kgm: 1000, lb: 454, lbs: 454, lbr: 454, oz: 28.35, onz: 28.35, g: 1, grm: 1, gal: 3785, gll: 3785 };
const heavy = text => Math.max(0, ...[...(text ?? "").toLowerCase().matchAll(/([\d.]+)\s*([a-z]+)/g)].map(([, n, unit]) => n * (GRAMS[unit] ?? 0))) > 2000;

const [, ...lines] = readFileSync(new URL("queries.tsv", import.meta.url), "utf8").trim().split("\n");
const score = {};
for (const line of lines) {
  const [set, kind, query, good, bad] = line.split("\t");
  const { found: numbers } = await find(query);
  const top = await Promise.all(numbers.slice(0, 5).map(row));
  const right = p => { const text = `${p.name} ${p.brand}`.toLowerCase(); return new RegExp(good).test(text) && !(bad && new RegExp(bad).test(text)) && !kitchen.has(p.code) && !heavy(p.weight); };
  const first = top.length > 0 && right(top[0]);
  for (const k of [set, `${set} ${kind}`]) { const s = score[k] ??= [0, 0, 0]; s[0] += first; s[1] += top.filter(right).length; s[2]++; }
  if (verbose && (set === "tune" || process.argv.includes("--all"))) console.log(first ? "  ok " : "WRONG", query, "->", top.slice(0, 3).map(p => `${p.name} (${p.brand}, ${p.weight})`).join(" | ") || "nothing");
}
for (const [k, [first, five, all]] of Object.entries(score)) console.log(`${k.padEnd(14)} first result right ${first}/${all}, right in the first five ${(five / all).toFixed(1)}`);

// Searching for a product's own name and brand must still find it. 300 random products, chosen once.
const products = readFileSync(new URL("products.tsv", import.meta.url), "utf8").trim().split("\n").slice(1).map(l => l.split("\t"));
const place = await Promise.all(products.map(async ([code, query]) => {
  const { found: numbers, used } = await find(query);
  if (used) console.log(`own name changed: ${query} -> ${used}`);
  const codes = (await Promise.all(numbers.slice(0, 20).map(row))).map(p => p.code);
  return codes.indexOf(code) < 0 ? 99 : codes.indexOf(code);
}));
const within = most => place.filter(p => p < most).length;
console.log(`own name       first ${within(1)}/${place.length}, in the first five ${within(5)}, on the first page ${within(20)}`);
