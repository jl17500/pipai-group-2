import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { catalog, search, suggestedScents } from "./src/catalog.js";
import { photoSources } from "./src/productArt.js";

const load = (name) => JSON.parse(readFileSync(new URL("../catalog/" + name, import.meta.url)));
const perfumes = Object.keys(load("listings.json")).map((id) => ({
  id, name: id, notes: [], category: "perfume",
}));
const products = catalog([...perfumes, ...load("care.json"), ...load("additions.json"), ...load("amazon_care.json")]);
const byId = Object.fromEntries(products.map((p) => [p.id, p]));

test("log suggestions mix familiar categories and leave Discover in its original order", () => {
  const order = products.map((p) => p.id);
  const suggestions = suggestedScents(products, byId, {});
  assert.deepEqual(suggestions.slice(0, 5).map((p) => p.category),
    ["wash", "laundry", "deodorant", "shampoo", "perfume"]);
  assert.equal(suggestions.length, order.length);
  assert.equal(new Set(suggestions.map((p) => p.id)).size, order.length);
  for (const p of suggestions.slice(0, 12)) {
    if (p.tile >= 0 || existsSync(new URL("./src/cutouts/" + p.id + ".webp", import.meta.url))) continue;
    assert.match(photoSources(p)[0], /^\/(photos|care)\//, p.id);
  }
  assert.deepEqual(products.map((p) => p.id), order);
});

test("rating a product rotates suggestions, retaining it in search and category filters", () => {
  const first = suggestedScents(products, byId, {});
  const picked = first[2];
  const next = suggestedScents(products, byId, { [picked.id]: { stars: 4 } });
  assert.notEqual(next[0].id, first[0].id);
  assert.ok(!next.includes(picked));
  assert.equal(next.length, products.length - 1);
  assert.ok(search(products, picked.name).includes(picked));
  assert.ok(search(products, "", picked.category).includes(picked));
  assert.deepEqual(suggestedScents([], {}, {}), []);
});
