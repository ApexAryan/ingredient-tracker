// Building blocks shared by every page.
const cache = new Map();

/** Load a data file once. Text files are asked for with their ending. */
export function get(path) {
  if (!cache.has(path)) cache.set(path, fetch(path.includes(".") ? `data/${path}` : `data/${path}.json`).then(r => {
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return path.includes(".") ? r.text() : r.json();
  }).catch(e => { cache.delete(path); throw e; }));
  return cache.get(path);
}

/** Build an element. Label text always goes in as text, never as HTML. */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
  return el;
}
export const n = x => x.toLocaleString("en-US");
export const many = (x, one) => `${n(x)} ${one}${x === 1 ? "" : "s"}`;
export const joined = items => items.flatMap((x, i) => i ? [", ", x] : [x]);

const NO_GRADE = "No health grade";
/** The grade as a colored letter. */
export const badge = (grade, size = "") => h("span", { class: `grade ${size} g${grade ?? "0"}` },
  h("span", { class: "hidden" }, grade ? "Health grade " : NO_GRADE), grade ?? h("span", { "aria-hidden": "true" }, "–"));
