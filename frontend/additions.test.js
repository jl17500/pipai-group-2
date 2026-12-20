import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { catalog, search } from "./src/catalog.js";
import { photoSources, productTint } from "./src/productArt.js";

const additions = JSON.parse(readFileSync(new URL("../catalog/additions.json", import.meta.url)));
const products = catalog(additions);
const amazonCare = JSON.parse(readFileSync(new URL("../catalog/amazon_care.json", import.meta.url)));

test("Amazon care products keep their listing images, searchable accents and rating counts", () => {
  const imported = catalog(amazonCare);
  assert.equal(imported.length, 3877);
  assert.ok(search(imported, "kerastase densifique", "shampoo").some(p => p.brand === "Kérastase"));
  assert.ok(search(imported, "olaplex", "shampoo").some(p => p.reviewCount === 67799));
  for (const p of imported) {
    assert.deepEqual(photoSources(p), ["/care/" + p.amazonParent + ".webp", p.image], p.id);
    assert.match(productTint(p), /^#[0-9a-f]{6}$/i, p.id);
  }
});

test("common names, shorthand and spelling variants find the intended fragrances", () => {
  for (const [query, expected] of [
    ["le labo colónes", "Santal 33"],
    ["perfume de mary altar", "Althaïr"],
    ["PDM Althair", "Althaïr"],
    ["diptyque", "Philosykos"],
    ["jo malones", "Wood Sage"],
    ["miss dior", "Blooming Bouquet"],
    ["gucci flora", "Gorgeous Gardenia"],
    ["liquid brun", "Liquid Brun"],
    ["bleu de channel", "Bleu de Chanel"],
    ["armani stronger with u", "Stronger With You Intensely"],
    ["creed", "Aventus Cologne"],
    ["versace", "Eros Flame"],
    ["lv imagination", "Imagination"],
    ["lv pacific", "Pacific Chill"],
    ["valentino", "Donna Born in Roma"],
  ]) {
    assert.ok(search(products, query, "perfume").some((p) => p.name.includes(expected)), query);
  }
  assert.deepEqual([...new Set(search(products, "LV").map((p) => p.brand))], ["Louis Vuitton"]);
});

test("a scent can be logged separately in every format", () => {
  assert.equal(search(products, "old spice", "soap").length, 4);
  assert.equal(search(products, "old spice after shave").length, 1);
  assert.equal(search(products, "old spice hair styling").length, 3);
  assert.ok(search(products, "method men").some((p) => p.name === "Sea + Surf"));
  const washes = search(products, "method body wash", "wash");
  assert.equal(washes.length, 14);
  assert.ok(washes.some((p) => p.name === "Pure Peace"));
  for (const category of ["wash", "deodorant", "lotion", "shampoo"]) {
    const matches = search(products, "old spice fiji", category);
    assert.ok(matches.some((p) => p.name === "Fiji"), category);
    assert.ok(matches.every((p) => p.scentGroup === "line-old-spice-fiji"));
  }
});

test("brand records keep their original source behind any starter thumbnails", () => {
  const starters = new Set(["old-spice-236", "old-spice-54", "care-method-pure-peace"]);
  for (const p of products) {
    const sources = starters.has(p.id) ? ["/photos/" + p.id + ".webp", p.image] : [p.image];
    assert.deepEqual(photoSources(p), sources, p.id);
    assert.match(productTint(p), /^#[0-9a-f]{6}$/i, p.id);
  }
});
