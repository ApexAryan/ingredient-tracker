// The person's answers and cart. They stay in this browser and are never sent anywhere.
const KEY = "ingredient-tracker";
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch { return {}; } };
let kept = read();

export const profile = () => kept.profile ?? null;
export const needs = () => kept.profile?.needs ?? [];
export const cart = () => kept.cart ?? [];
export function save(change) {
  kept = { ...kept, ...change };
  try { localStorage.setItem(KEY, JSON.stringify(kept)); } catch { /* private window: keep it for this visit only */ }
  dispatchEvent(new Event("cart"));
}
export function erase() {
  kept = {};
  try { localStorage.removeItem(KEY); } catch { /* nothing was kept */ }
  dispatchEvent(new Event("cart"));
}
/** entry: { code } for a product or { basic } for a plain food. */
const same = (a, b) => a.code === b.code && a.basic === b.basic;
export function put(entry) {
  const now = cart(), at = now.findIndex(x => same(x, entry));
  save({ cart: at < 0 ? [...now, { count: 1, used: 1, ...entry }] : now.map((x, i) => i === at ? { ...x, count: x.count + (entry.count ?? 1) } : x) });
}
export const change = (entry, more) => save({ cart: cart().map(x => same(x, entry) ? { ...x, ...more } : x) });
export const remove = entry => save({ cart: cart().filter(x => !same(x, entry)) });
export const replace = (entry, code) => { const { count, used } = entry; remove(entry); put({ code, count, used }); };
addEventListener("storage", e => { if (e.key === KEY) { kept = read(); dispatchEvent(new Event("cart")); } });
