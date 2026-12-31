// Text helpers with no page code, so they can be tested with Node.

const ACRONYMS = /\b(bht|bha|tbhq|edta|msg|dha|epa|mct|gmo|rbst|fd&c|d&c)\b/g;

/** "RED 40" -> "Red 40", "VITAMIN B12" -> "Vitamin B12", "TBHQ" stays as it is. */
export function ingredientName(name) {
  const s = name.toLowerCase()
    .replace(ACRONYMS, m => m.toUpperCase())
    .replace(/\bvitamin ([a-z]\d*)\b/g, (_, v) => `vitamin ${v.toUpperCase()}`);
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** "2026-08-20" -> "Aug 20, 2026", without the time zone shifting the day. */
export function day(iso) {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-US",
    { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
}

export const words = text => text.toLowerCase().split(/\s+/).filter(Boolean);

// "Cucumbers," and "CUCUMBER" count as the same word.
const key = word => word.toLowerCase().replace(/[^\p{L}\p{N}%&#]/gu, "").replace(/(?<=\p{L}{3})s$/u, "");

/**
 * Compare two labels word by word, ignoring capitals and punctuation.
 * Returns [before, after], each a list of { text, changed }.
 */
export function diff(before, after) {
  const a = before.match(/\S+/g) ?? [], b = after.match(/\S+/g) ?? [];
  const ka = a.map(key), kb = b.map(key), w = b.length + 1;
  const best = new Uint16Array((a.length + 1) * w); // longest shared run of words from (i, j) onward
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      best[i * w + j] = ka[i] === kb[j] ? best[(i + 1) * w + j + 1] + 1 : Math.max(best[(i + 1) * w + j], best[i * w + j + 1]);

  const out = [[], []];
  const push = (side, word, k, changed) => {
    if (!k) changed = false; // a stray "." is never a change
    const last = out[side].at(-1);
    if (last && last.changed === changed) last.text += ` ${word}`;
    else out[side].push({ text: word, changed });
  };
  let i = 0, j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && ka[i] === kb[j]) { push(0, a[i], ka[i++], false); push(1, b[j], kb[j++], false); }
    else if (j >= b.length || (i < a.length && best[(i + 1) * w + j] >= best[i * w + j + 1])) push(0, a[i], ka[i++], true);
    else push(1, b[j], kb[j++], true);
  }
  return out;
}

/** Words to search for. The same rule as search_words in ingredient_tracker/catalog.py. */
export const searchWords = (text, skip = []) => [...new Set(text.toLowerCase().replace(/['’]/g, "").normalize("NFKD")
  .replace(/[\u0300-\u036f]/g, "").match(/[a-z0-9]+/g) ?? [])].filter(w => !skip.includes(w));

/** The file that lists every word starting with these letters. */
export const wordFile = word => word.slice(0, 3);

/**
 * Products that have every word, best first. files holds one { word: gaps } per search word.
 * The last word may be unfinished, and "cookies" also finds "cookie".
 */
export function matches(terms, files) {
  let found = null; // product number -> how many words matched only in part
  terms.forEach((term, i) => {
    const one = new Map(), single = term.length > 3 && term.endsWith("s") ? term.slice(0, -1) : term;
    for (const [word, gaps] of Object.entries(files[i])) {
      const whole = word === term || word === single || word === `${single}s`;
      if (!whole && !(term.length > 2 && word.startsWith(term))) continue;
      let at = 0;
      for (const gap of gaps) {
        at += gap;
        if (found && !found.has(at)) continue;
        one.set(at, Math.min(one.get(at) ?? 1, whole ? 0 : 1));
      }
    }
    if (found) for (const [at, partial] of one) one.set(at, partial + found.get(at));
    found = one;
  });
  return [...found ?? []].sort((a, b) => a[1] - b[1] || a[0] - b[0]).map(([at]) => at);
}
