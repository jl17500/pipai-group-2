import test from "node:test";
import assert from "node:assert/strict";
import { compareFour, tiedFamilies } from "./src/quizChoices.js";
import { personalPicks, recommendations } from "./src/catalog.js";

function permutations(items) {
  return !items.length
    ? [[]]
    : items.flatMap((i) => permutations(items.filter((v) => v !== i)).map((p) => [i, ...p]));
}

test("adaptive comparisons recover every strict order without redundant pairs", () => {
  const totals = {};
  for (const order of permutations([0, 1, 2, 3])) {
    const picks = [],
      seen = new Set();
    let result = compareFour(picks);
    while (result.pair) {
      const [a, b] = result.pair;
      const key = [a, b].sort().join();
      assert(!seen.has(key));
      seen.add(key);
      picks.push(order.indexOf(a) < order.indexOf(b) ? a : b);
      result = compareFour(picks);
    }
    assert.deepEqual(result.ranked, order);
    totals[picks.length] = (totals[picks.length] || 0) + 1;
  }
  assert.deepEqual(totals, { 4: 8, 5: 16 });
});

test("ask only about families tied for the lead", () => {
  const grids = [["scent", "", [["a"], ["b"], ["c"], ["d"]]]];
  const ranks = { scent_a: 1, scent_b: 2, scent_c: 3, scent_d: 4 };
  assert.deepEqual(tiedFamilies(grids, ranks), ["fresh"]);
  const other = ["aroma", "", grids[0][2]];
  assert.deepEqual(
    tiedFamilies([...grids, other], { ...ranks, aroma_a: 2, aroma_b: 1, aroma_c: 3, aroma_d: 4 }),
    ["fresh", "floral"],
  );
});

test("excluded notes stay out of routine, cheaper and related recommendations", () => {
  const products = ["a", "b", "c"].map((id) => ({
    id,
    name: id,
    category: "shampoo",
    family: "sweet",
    notes: ["vanilla", "coconut"],
    variants: [],
  }));
  const profile = { ratings: [], excludedIds: ["b"], personal: { a: 4.1, b: 5, c: 4.5 } };
  assert.deepEqual(
    personalPicks(products, profile, "shampoo").map((p) => p.id),
    ["c", "a"],
  );
  assert.deepEqual(
    recommendations(products, products[0], null, profile).similar.map((p) => p.id),
    ["c"],
  );
});
