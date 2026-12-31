// Reads a barcode with the phone's camera or from a photo. The picture is never sent anywhere.
import { h } from "./dom.js";

const FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"], EVERY = 200; // milliseconds between looks

/** The 12-digit number behind a short UPC-E one, which small packages use. */
export function fullUpc(short) {
  const s = short.length === 8 ? short.slice(1, 7) : short, last = s[5];
  const body = last < "3" ? `${s.slice(0, 2)}${last}0000${s.slice(2, 5)}` : last === "3" ? `${s.slice(0, 3)}00000${s.slice(3, 5)}` : last === "4" ? `${s.slice(0, 4)}00000${s[4]}` : `${s.slice(0, 5)}0000${last}`;
  const first = (short.length === 8 ? short[0] : "0") + body;
  const sum = [...first].reduce((t, d, i) => t + d * (i % 2 ? 1 : 3), 0);
  return first + (10 - sum % 10) % 10;
}
/** Digits to look up, or null when it is not a product barcode. */
export const productCode = (format, text) => /^\d{6,14}$/.test(text ?? "") ? /upc[-_ ]?e/i.test(format) ? fullUpc(text) : text : null;

let reader;
/** The browser's own barcode reader when it has one, else zxing-wasm. Loaded only when a scan starts. */
function loadReader() {
  reader ??= (async () => {
    const supported = "BarcodeDetector" in globalThis ? await BarcodeDetector.getSupportedFormats() : [];
    // Some browsers read UPC-A as EAN-13 and don't list it.
    if (FORMATS.every(f => f === "upc_a" || supported.includes(f))) {
      const own = new BarcodeDetector({ formats: FORMATS.filter(f => supported.includes(f)) });
      return async picture => (await own.detect(picture)).map(b => productCode(b.format, b.rawValue)).find(Boolean) ?? null;
    }
    await new Promise((done, fail) => document.head.append(h("script", { src: "vendor/zxing_reader.js", onload: done, onerror: () => fail(new Error("The barcode reader didn’t load")) })));
    await ZXingWASM.prepareZXingModule({ overrides: { locateFile: file => `vendor/${file}` }, fireImmediately: true });
    const canvas = h("canvas"), pen = canvas.getContext("2d", { willReadFrequently: true });
    return async picture => {
      const width = picture.videoWidth ?? picture.width, height = picture.videoHeight ?? picture.height, scale = Math.min(1, 1600 / Math.max(width, height));
      canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
      pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
      const found = await ZXingWASM.readBarcodes(pen.getImageData(0, 0, canvas.width, canvas.height), { formats: ["EAN13", "EAN8", "UPCA", "UPCE"], maxNumberOfSymbols: 4 });
      return found.map(b => productCode(b.format, b.text)).find(Boolean) ?? null;
    };
  })().catch(e => { reader = undefined; throw e; });
  return reader;
}
export const readBarcode = async picture => (await loadReader())(picture);

/** Opens the scanner. found(code) returns a message when the product isn't known, or nothing when it opened the page. */
export function openScanner(found) {
  const video = h("video", { playsinline: true, muted: true, "aria-label": "Camera" }), note = h("p", { "aria-live": "polite" }, "Starting the camera…");
  video.muted = true;
  const file = h("input", { type: "file", accept: "image/*", onchange: () => fromPhoto(file.files[0]) });
  const box = h("dialog", { class: "scanner", "aria-label": "Scan a barcode" }, h("h2", {}, "Scan a barcode"), video, note,
    h("div", { class: "buttons" }, h("label", { class: "button" }, "Use a photo", file), h("button", { type: "button", onclick: () => box.close() }, "Close")),
    h("p", { class: "meta" }, "The picture stays on your device. You can also type the number under the barcode into the search box."));
  let stream, open = true, last;
  const stop = () => { open = false; stream?.getTracks().forEach(t => t.stop()); box.remove(); };
  box.addEventListener("close", stop);
  // The page behind may change, for example with the back button.
  addEventListener("hashchange", () => box.close(), { once: true });

  async function use(code) {
    const message = await found(code);
    if (message && open) note.textContent = message; else if (open) box.close();
  }
  async function fromPhoto(photo) {
    if (!photo) return;
    note.textContent = "Reading the photo…";
    try {
      const code = await readBarcode(await createImageBitmap(photo));
      if (code) await use(code); else note.textContent = "No barcode found in that photo. Try a closer, sharper one.";
    } catch (e) { console.error(e); note.textContent = "That photo couldn’t be read."; }
    file.value = "";
  }
  async function watch() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "environment", width: { ideal: 1280 } } });
    } catch (e) {
      video.hidden = true;
      note.textContent = e.name === "NotAllowedError" ? "The camera is blocked for this site. Allow it in your browser’s settings, or use a photo." : "No camera was found. Use a photo instead.";
      return;
    }
    if (!open) { stream.getTracks().forEach(t => t.stop()); return; }
    video.srcObject = stream;
    await video.play();
    note.textContent = "Hold the barcode in front of the camera.";
    while (open) {
      const code = video.readyState >= 2 ? await readBarcode(video) : null;
      if (code && code !== last && open) { last = code; await use(code); }
      await new Promise(next => setTimeout(next, EVERY));
    }
  }
  document.body.append(box);
  box.showModal();
  if (navigator.mediaDevices?.getUserMedia) watch().catch(e => { console.error(e); if (open) note.textContent = "The camera stopped. Use a photo, or type the number."; });
  else { video.hidden = true; note.textContent = "This browser can’t use the camera here. Use a photo instead."; }
}
