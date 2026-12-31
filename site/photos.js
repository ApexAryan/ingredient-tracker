// Product photos. They load from Open Food Facts or a brand's SmartLabel page, and are never copied here.
// To turn all of them off, set PHOTOS to false.
import { badge, h } from "./dom.js";

const PHOTOS = true, HOST = "https://images.openfoodfacts.org/images/products/";

/** photo is "front_en.55" for Open Food Facts, or a full address for SmartLabel. size: 100, 200 or 400 pixels. Null if there is none that size. */
export function photoUrl({ code, photo }, size) {
  if (!PHOTOS || !photo) return null;
  if (photo.startsWith("https://")) return size > 200 ? photo : null; // these come in one size, up to 8 MB, so never in lists
  const c = code.padStart(13, "0"); // the same folders as folder in ingredient_tracker/photos.py
  return `${HOST}${c.slice(0, 3)}/${c.slice(3, 6)}/${c.slice(6, 9)}/${c.slice(9)}/${photo}.${size}.jpg`;
}

// No page address is sent with the request, and one that fails leaves the empty box.
const image = (src, alt) => h("img", { src, alt, loading: "lazy", decoding: "async", referrerpolicy: "no-referrer", onerror: e => e.currentTarget.remove() });

/** A small photo with the health grade in its corner, for lists. */
export function thumb(product) {
  const src = photoUrl(product, 100);
  return h("span", { class: "thumb" }, src && image(src, ""), badge(product.grade));
}

/** The photo on a product page, with its credit. */
export function photo(product) {
  const src = photoUrl(product, 400);
  if (!src) return null;
  const box = h("figure", { class: "photo" }, image(src, `Package of ${product.name}`), h("figcaption", { class: "meta" }, product.photo.startsWith("https://") ? "Photo from the brand’s SmartLabel page"
    : ["Photo by ", h("a", { href: `https://world.openfoodfacts.org/product/${product.code.padStart(13, "0")}` }, "Open Food Facts"), " volunteers, ", h("a", { href: "https://creativecommons.org/licenses/by-sa/3.0/" }, "CC BY-SA"), ". It may show an older package."]));
  box.querySelector("img").addEventListener("error", () => box.remove());
  return box;
}
