// Addresses of the small pages written by ingredient_tracker/pages.mjs, which links and search engines can read.
import { h } from "./dom.js";

/** Products with a recent label, a grade and a photo have a page of their own. s is summary.json. */
export const hasPage = (p, s) => p.number < s.recent && Boolean(p.grade && p.photo);
export const productPath = code => `p/${code}.html`;
/** "M&M'S" has the key "M&MS", and its page is brand/m-and-ms.html. */
export const brandPath = key => `brand/${key.toLowerCase().replaceAll("&", " and ").replaceAll("%", " percent ").match(/[a-z0-9]+/g).join("-")}.html`;

/** Shares the small page when there is one, else the address shown now. */
export function shareButton(title, path) {
  const button = h("button", { type: "button", class: "small", onclick: async () => {
    const url = path ? new URL(path, document.baseURI.split("#")[0]).href : location.href;
    try {
      if (navigator.share) return await navigator.share({ title, url });
      await navigator.clipboard.writeText(url);
      button.textContent = "Link copied";
    } catch (e) {
      if (e.name === "AbortError") return; // closed without sharing
      prompt("Copy this link:", url);
    }
    setTimeout(() => { button.textContent = "Share"; }, 2000);
  } }, "Share");
  return button;
}
