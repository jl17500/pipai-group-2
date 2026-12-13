import { test } from "node:test";
import assert from "node:assert/strict";
import { bestMatch, scoreFor, personalPicks, search, catalog } from "./src/catalog.js";

const products = [
  { id: "a", category: "shampoo" },
  { id: "b", category: "oil" },
  { id: "c", category: "oil" },
  { id: "d", category: "perfume", mix: "fresh:1" },
  { id: "e", category: "wash" },
];
const profile = {
  family: "fresh",
  estimates: { a: 4, b: 4.5, c: 4, "fresh:1": 4.2, e: 4.2 },
  personal: { a: 4.8, d: 4.9 },
  ratings: [{ id: "b" }],
  swapped: ["c"],
  matches: [{ id: "e" }],
};

test("card, detail and sort use the latest personal prediction", () => {
  assert.equal(scoreFor(profile, products[0]), 4.8);
  assert.equal(scoreFor({ estimates: profile.estimates }, products[3]), 4.2);
  assert.equal(scoreFor({}, products[3]), undefined);
  assert.deepEqual(
    [...products].sort(bestMatch(profile)).map((p) => p.id),
    ["d", "a", "b", "e", "c"],
  );
});
test("routine skips current, swapped and tried products and works without photos", () => {
  assert.deepEqual(personalPicks(products, profile, "all"), [products[0]]);
  assert.deepEqual(personalPicks(products, profile, "oil"), []);
  assert.deepEqual(personalPicks(products, { ratings: [], personal: { c: 4.2, b: 3.2 } }, "oil"), [
    products[2],
  ]);
});

test("Tide results exclude High Tides while partial search still works", () => {
  const items = catalog([
    { id: "one", brand: "Tide", name: "Original Liquid", category: "laundry", notes: ["tide original"] },
    { id: "two", brand: "Cedar", name: "High Tides", category: "candle", notes: ["woody"] },
  ]);
  assert.deepEqual(
    search(items, "Tide", "all").map((p) => p.id),
    ["one"],
  );
  assert.equal(search(items, "tid", "all").length, 2);
  assert.equal(search(items, "Tide detergent", "all").length, 1);
});
