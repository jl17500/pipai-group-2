import assert from "node:assert/strict";
import test from "node:test";
import { readdirSync, readFileSync } from "node:fs";
import { catalog } from "./src/catalog.js";
import { photoSources, productTint } from "./src/productArt.js";
import thumbnails from "./src/thumbnailTints.json" with { type: "json" };

const load = (name) => JSON.parse(readFileSync(new URL("../catalog/" + name, import.meta.url)));
const listings = Object.entries(load("listings.json")).map(([id, [store, photo]]) =>
  ({ id, store, photo, name: id, notes: [] }));
const products = catalog([...listings, ...load("care.json")]);

test("every Amazon care thumbnail matches its parent", () => {
  const rows = load("amazon_care.json");
  const names = readdirSync(new URL("./public/care/", import.meta.url));
  assert.deepEqual(names.sort(), rows.map((p) => p.amazonParent + ".webp").sort());
});

test("every packaged thumbnail is indexed and every index entry points at a file", () => {
  const names = readdirSync(new URL("./public/photos/", import.meta.url)).filter(n => n.endsWith(".webp"));
  assert.deepEqual(names.sort(), Object.keys(thumbnails).map(id => id + ".webp").sort());
});

test("catalog photos load locally first and retain their own source as backup", () => {
  const cutouts = new Set(readdirSync(new URL("./src/cutouts/", import.meta.url)));
  for (const p of products) {
    assert.match(productTint(p), /^#[0-9a-f]{6}$/i, p.id);
    if (p.tile >= 0) continue;
    const file = p.id + ".webp";
    const cutout = cutouts.has(file) ? "/cutouts/" + file : null;
    const sources = photoSources(p, cutout);
    if (p.id === "B005OTXMWU") {
      assert.deepEqual(sources, []);
      continue;
    }
    assert.equal(sources[0], cutout || "/photos/" + file, p.id);
    if (p.id === "B000GHVK9M") {
      assert.equal(sources[1], "https://img.fragrancex.com/images/products/parent/medium/939w.jpg");
    } else {
      assert.equal(sources[1], p.image || "https://m.media-amazon.com/images/I/" + p.photo);
    }
  }
});

test("the tint follows packaging, then scent, independently of interface colors", () => {
  assert.equal(productTint({ id: "care-4439539646534" }), "#eaba87");
  const rose = { id: "new", category: "oil", notes: ["rose"] };
  assert.equal(productTint(rose), productTint({ ...rose, id: "other", category: "lotion" }));
  assert.notEqual(productTint(rose), productTint({ ...rose, notes: ["lavender"] }));
  assert.deepEqual(photoSources({ ...rose, image: "https://example.com/product.webp" }), ["https://example.com/product.webp"]);
});
