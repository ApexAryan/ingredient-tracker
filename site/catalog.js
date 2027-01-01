// Finds products in the small files written by ingredient_tracker/catalog.py.
import { get } from "./dom.js";
import { check } from "./diet.js";
import { facts } from "./health.js";
import { recallsFor, recallStatus } from "./recalls.js";
import { needs } from "./store.js";
import { closest, matches, misfit, searchWords, wordFile } from "./text.js";

export const settings = () => get("summary");
// A missing file means there is nothing to find. Any other error is a real one.
const none = (error, empty) => { if (/: 404$/.test(error.message)) return empty; throw error; };

/** A product's number from its barcode, or null. */
export async function numberOf(code) {
  code = code.replace(/^0+/, ""); // they are stored without leading zeros
  try {
    return (await get(`codes/${code.slice(-3)}`))[code] ?? null;
  } catch (e) { return none(e, null); }
}
export async function item(number) {
  const s = await settings(), found = (await get(`items/${Math.floor(number / s.perItems)}`))[number % s.perItems];
  return { ...found, number };
}
export async function row(number) {
  const s = await settings(), [code, name, brand, grade, year, changed, weight, photo] = (await get(`rows/${Math.floor(number / s.perRows)}`))[number % s.perRows];
  return { number, code, name, brand, grade, year, changed, weight, photo };
}

/** True if the product's label is from 2024 or later. */
export const isRecent = (number, s) => number < s.recent || (number >= s.shoppers && number < s.kitchenRecent);

const FEW = 10;      // with fewer results than this, a word may be misspelled
const REORDER = 60;  // the first results are put in a better order by looking at their names

let known = null;
const vocabulary = async () => known ??= new Map((await get("vocabulary.txt")).split("\n").map(line => { const [w, n] = line.split(" "); return [w, +n]; }));

async function lookUp(terms, s) {
  const files = await Promise.all(terms.map(t => get(`words/${wordFile(t)}`).catch(e => none(e, {})))), found = matches(terms, files);
  const first = await Promise.all(found.slice(0, REORDER).map(async (number, i) => {
    const p = await row(number);
    return { number, i, group: number >= s.shoppers ? 1 : 0, misfit: misfit(terms, p.name, p.brand) };
  }));
  first.sort((a, b) => a.group - b.group || a.misfit - b.misfit || a.i - b.i);
  return [...first.map(x => x.number), ...found.slice(REORDER)];
}

/**
 * Product numbers for a search, best first: { found, used }. used is the corrected search when the one typed looks
 * misspelled, else null. Quotes around a search turn that off.
 */
export async function find(query) {
  const s = await settings(), digits = query.replace(/[\s-]/g, "");
  if (/^\d{6,14}$/.test(digits)) {
    const number = await numberOf(digits);
    if (number !== null) return { found: [number], used: null };
  }
  const terms = searchWords(query, s.skip);
  if (!terms.length) return { found: [], used: null };
  const found = await lookUp(terms, s);
  if (found.length >= FEW || /^\s*".*"\s*$/.test(query)) return { found, used: null };
  const words = await vocabulary(), better = terms.map(t => closest(t, words) ?? t);
  if (better.every((t, i) => t === terms[i])) return { found, used: null };
  const instead = await lookUp(better, s);
  return instead.length > found.length ? { found: instead, used: better.join(" ") } : { found, used: null };
}

/** The product checked against the person's needs, or null when none are set. */
export const checked = (product, s) => needs().length ? check(product, needs(), facts(product, s)) : null;

/** Swaps that fit the person's needs: [{ product, closeness, parts, diet }]. Ones that conflict or are recalled are left out. */
export async function swaps(product) {
  const [s, recalled] = await Promise.all([settings(), recallStatus()]);
  const all = (await Promise.all((product.swaps ?? []).map(async ([number, closeness, name, type, ingredients, balance]) => {
    const swap = await item(number);
    return { product: swap, closeness, parts: { Name: name, "Type of food": type, Ingredients: ingredients, "Protein, carb and fat balance": balance }, diet: checked(swap, s) };
  }))).filter(x => !recallsFor(recalled, x.product).open.length);
  return { fit: all.filter(x => x.diet?.status !== "conflict"), left: all.filter(x => x.diet?.status === "conflict").length };
}
