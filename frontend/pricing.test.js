import test from "node:test";
import assert from "node:assert/strict";
import {
  variantsFor,
  sizeOptions,
  priceHistory,
  priceScale,
  priceWindow,
  priced,
  noBudget,
  forLess,
} from "./src/pricing.js";

const product = {
  id: 1,
  name: "One",
  category: "perfume",
  notes: ["citrus", "rose"],
  variants: variantsFor([
    { size: "50 ml", store: "A", price: 30 },
    { size: "100 ml", store: "A", price: 75 },
    { size: "100 ml", store: "B", price: 65 },
  ]),
};
test("Only compare identical sizes across stores, with lowest first", () => {
  const [item] = priced([product], noBudget, true);
  assert.deepEqual(
    item.deal.rows.map((row) => row.price),
    [65, 75],
  );
  assert.deepEqual(priced([product], { min: "", max: "50" }, true), []);
});
test("Budget selects the matching size and excludes unpriced products", () => {
  const rows = [{ variants: [] }, product];
  const result = priced(rows, { min: "30", max: "30" });
  assert.equal(result.length, 1);
  assert.equal(result[0].deal.size, "50 ml");
  assert.equal(priced(rows, noBudget, false, "high")[0].id, 1);
});
test("Alternatives require same category, same size, shared notes and savings", () => {
  const other = { ...product, id: 2, name: "Two", variants: [{ size: "100 ml", price: 50 }] };
  const items = [
    product,
    other,
    { ...other, category: "oil" },
    { ...other, notes: ["citrus"] },
    { ...other, variants: [{ size: "100 ml", price: 60 }] },
    { ...other, variants: [{ size: "10 ml", price: 5 }] },
  ];
  const cheaper = forLess(items, product, product.variants[0]);
  assert.deepEqual(
    cheaper.map((r) => r.p.id),
    [2],
  );
});
test("Size buttons run small to large without changing the preferred comparison", () => {
  const variants = variantsFor([
    { size: "100 ml", store: "A", price: 330 },
    { size: "50 ml", store: "A", price: 235 },
    { size: "250 ml", store: "A", price: 500 },
    { size: "100 ml", store: "B", price: 229.99 },
  ]);
  assert.deepEqual(sizeOptions(variants), ["50 ml", "100 ml", "250 ml"]);
  assert.equal(variants[0].size, "100 ml");
  const sizes = ["1 Liter", "385 ml", "90 ml", "1 Liter Refill"];
  assert.deepEqual(sizeOptions(sizes.map((size) => ({ size }))), [
    "90 ml",
    "385 ml",
    "1 Liter",
    "1 Liter Refill",
  ]);
});
test("History shows the daily minimum across stores and ignores advertised list prices", () => {
  const offers = [
    { date: "2026-12-13", price: 12, listPrice: 30, history: [["2026-12-12", 16]] },
    {
      date: "2026-12-13",
      price: 14,
      history: [
        ["2026-12-12", 12],
        ["2026-12-09", 14],
      ],
    },
  ];
  assert.deepEqual(priceHistory(offers), [
    ["2026-12-09", 14],
    ["2026-12-12", 12],
    ["2026-12-13", 12],
  ]);
  assert.equal(priceHistory([]), null);
  assert.equal(priceHistory([{ date: "2026-12-13", price: 12, listPrice: 30 }]), null);
});
test("The line chart has a readable dollar scale even for a flat price", () => {
  for (const prices of [
    [229.99, 229.99],
    [330, 210, 280, 265, 249.99],
    [1, 10],
    [9.99, 9.98],
  ]) {
    const ticks = priceScale(prices.map((p, i) => [i, p]));
    assert.equal(new Set(ticks).size, 5);
    assert.ok(ticks[0] >= Math.max(...prices));
    assert.ok(ticks.at(-1) <= Math.min(...prices));
    assert.ok(ticks.at(-1) >= 0);
  }
});
test("History windows include their first day, skip gaps and end on the latest record", () => {
  const history = [
    ["2025-12-30", 50],
    ["2025-12-31", 55],
    ["2026-01-06", 60],
  ];
  assert.deepEqual(priceWindow(history, 7), {
    start: "2025-12-31",
    end: "2026-01-06",
    points: history.slice(1),
  });
  assert.deepEqual(priceWindow(history, 0).points, history);
  assert.deepEqual(priceWindow(history, 30).points, history);
  assert.deepEqual(priceWindow(history, 90).points, history);
  assert.equal(priceWindow([history[0], history[2]], 7).points.length, 1);
});
