import { test } from "node:test";
import assert from "node:assert/strict";
import {
  matchReason,
  bestMatch,
  scoreFor,
  personalPicks,
  recommendations,
  search,
  catalog,
} from "./src/catalog.js";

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

test("routine shows one format per scent and respects past choices across formats", () => {
  const rows = [
    { id: "one", category: "shampoo", scentGroup: "native-citrus" },
    { id: "two", category: "conditioner", scentGroup: "native-citrus" },
    { id: "three", category: "conditioner" },
  ];
  const user = { ratings: [], family: "fresh", estimates: { one: 4.8, two: 4.7, three: 4.6 } };
  assert.deepEqual(personalPicks(rows, user, "all"), [rows[0], rows[2]]);
  for (const past of [{ ratings: [{ id: "one" }] }, { swapped: ["one"] }, { matches: [{ id: "one" }] }]) {
    assert.deepEqual(personalPicks(rows, { ...user, ...past }, "conditioner"), [rows[2]]);
  }
  assert.deepEqual(personalPicks(products, profile, "perfume"), [products[3]]);
});

test("product suggestions skip repeats, use match scores for ties, and keep real price comparisons", () => {
  const make = (id, group, price) => ({
    id,
    name: id,
    category: "wash",
    notes: ["rose", "jasmine"],
    family: "floral",
    scentGroup: group,
    variants: [{ size: "50 ml", price }],
  });
  const source = make("original", "rose", 50);
  const items = [
    source,
    make("sibling", "rose", 12),
    make("tried", "bad", 10),
    make("other-format", "bad", 9),
    make("swapped", "skip", 18),
    make("deal", "deal", 30),
    make("other-deal", "deal", 40),
    make("low", "lower", 60),
    make("high", "higher", 60),
    make("copy", "higher", 80),
    { ...make("unrelated", "mint", 60), notes: ["mint"], family: "fresh" },
  ];
  const user = {
    ratings: [{ id: "tried", stars: 1 }],
    swapped: ["swapped"],
    personal: { high: 4.6, low: 4, copy: 4.1, unrelated: 5 },
  };
  const picks = recommendations(items, source, source.variants[0], user);
  assert.deepEqual(
    picks.cheaper.map((row) => row.p.id),
    ["deal"],
  );
  assert.deepEqual(
    picks.similar.map((p) => p.id),
    ["high", "low"],
  );
  user.personal.low = 5;
  assert.equal(recommendations(items, source, source.variants[0], user).similar[0].id, "low");
});

test("a quiz link is specific only when the catalog supports it", () => {
  const profile = { family: "sweet", firstChoices: ["coconut", "bakery", "vanilla_tonka"] };
  assert.match(matchReason(profile, { notes: ["coconut"] }), /coconut/);
  assert.doesNotMatch(matchReason(profile, { family: "sweet", notes: ["caramel"] }), /coconut|vanilla/);
  assert.equal(matchReason(profile, { family: "fresh", notes: ["mint"] }), "");
  assert.equal(scoreFor({ estimates: { "fresh:1": 3, d: 4 } }, products[3]), 4);
});

test("routine favors exact quiz choices across categories when predictions tie", () => {
  const pool = [
    { id: "a", category: "wash", notes: ["woody"] },
    { id: "b", category: "wash", notes: ["cedar"] },
    { id: "c", category: "oil", notes: ["vanilla"] },
    { id: "d", category: "oil", notes: ["sandalwood"] },
  ];
  const user = {
    family: "woody",
    firstChoices: ["cedar_sandalwood"],
    ratings: [],
    personal: { a: 4, b: 4, c: 4, d: 4 },
  };
  assert.deepEqual(
    personalPicks(pool, user, "all").map((p) => p.id),
    ["b", "d"],
  );
  user.personal.a = 4.1;
  assert.deepEqual(
    personalPicks(pool, user, "all").map((p) => p.id),
    ["a", "d"],
  );
});
