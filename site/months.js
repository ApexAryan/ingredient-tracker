// What's new: one page per month, and the newest month for the home page.
import { get, h, many, n } from "./dom.js";
import { recallsIn } from "./recalls.js";
import { ingredientName } from "./text.js";

/** "2026-10" -> "October 2026" */
export const monthName = month => new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-US", { year: "numeric", month: "long", timeZone: "UTC" });

/** [{ month, usda, brands, added, removed }], newest first. usda and brands count label changes by where they were seen. */
export const months = async () => (await get("months")).map(([month, usda, brands, added, removed]) => ({ month, usda, brands, added, removed }));
/** The newest month with new USDA labels. Later ones only have a few labels from brands' own pages so far. */
export const newest = list => list.find(m => m.usda > 0) ?? list[0];

const top = (title, found, sign, cls) => found.length > 0 && h("div", {}, h("h2", {}, title), h("ol", { class: "plainlist" }, found.map(([name, count]) =>
  h("li", {}, h("a", { class: cls, href: `#/ingredient/${encodeURIComponent(name)}` }, `${sign} ${ingredientName(name)}`), h("span", { class: "meta" }, ` ${many(count, "label")}`)))));

/** load has { dyes, organic, allergens, products }, each a function that gives all entries for a list. Null if there is no such month. */
export async function monthPage(arg, load, list) {
  const all = await months(), now = arg ? all.find(m => m.month === arg) : newest(all);
  if (!now) return null;
  const at = all.indexOf(now), step = (m, text) => m && h("a", { class: "button", href: `#/month/${m.month}` }, text(monthName(m.month)));
  const inMonth = async name => (await load[name]()).filter(e => e.seen.startsWith(now.month));
  const [products, dyes, allergens, organic, recalled] = await Promise.all([inMonth("products"), inMonth("dyes"), inMonth("allergens"), inMonth("organic"), recallsIn(now.month)]);
  const views = [["Changed ingredients", products], ["Dropped dyes", dyes], ["New allergens", allergens], ["Lost “organic”", organic]].filter(([, found]) => found.length);
  const out = h("div", {}), tabs = h("div", { class: "tabs", role: "group", "aria-label": "Show products that" });
  const pick = (found, button) => {
    for (const b of tabs.children) b.setAttribute("aria-pressed", b === button);
    out.replaceChildren(...list(found).filter(Boolean));
  };
  for (const [text, found] of views) tabs.append(h("button", { type: "button", onclick: e => pick(found, e.currentTarget) }, `${text} (${n(found.length)})`));
  if (views.length) pick(views[0][1], tabs.children[0]);
  const picker = h("select", { "aria-label": "Month", onchange: e => { location.hash = `#/month/${e.currentTarget.value}`; } }, all.map(m => h("option", { value: m.month, selected: m === now }, monthName(m.month))));
  return [`What’s new in ${monthName(now.month)}`, h("h1", {}, `What’s new in ${monthName(now.month)}`),
    h("p", {}, now.usda > 0 && `${many(now.usda, "label")} changed in USDA’s records. `, now.brands > 0 && `${many(now.brands, "newer label")} on brands’ SmartLabel pages ${now.brands === 1 ? "shows" : "show"} a change. `,
      recalled && h("a", { href: "#/recalls" }, `FDA posted ${many(recalled.length, "food recall")}`), recalled && "."),
    h("div", { class: "filters" }, step(all[at + 1], m => `← ${m}`), picker, step(all[at - 1], m => `${m} →`)),
    h("section", { class: "two" }, top("Most often added", now.added, "+", "new"), top("Most often removed", now.removed, "−", "gone")),
    h("p", { class: "meta" }, "The month is when USDA first showed the label or the brand dated it. The recipe may have changed earlier. A product that changed again later is listed under the later month."),
    tabs, out];
}
