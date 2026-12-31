import assert from "node:assert/strict";
import { test } from "node:test";
import { photoUrl } from "../site/photos.js";

test("photo addresses", () => {
  assert.equal(photoUrl({ code: "16000196131", photo: "front_en.55" }, 100), "https://images.openfoodfacts.org/images/products/001/600/019/6131/front_en.55.100.jpg");
  assert.equal(photoUrl({ code: "1", photo: "https://smartlabel.example/a.jpg" }, 400), "https://smartlabel.example/a.jpg");
  assert.equal(photoUrl({ code: "1", photo: "https://smartlabel.example/a.jpg" }, 100), null); // too large for a list
  assert.equal(photoUrl({ code: "1" }, 100), null);
});
