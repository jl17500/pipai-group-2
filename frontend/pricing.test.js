import test from "node:test";
import assert from "node:assert/strict";
import {
  variantsFor,
  shopLabel,
  sizeOptions,
  priceHistory,
  priceTimeline,
  priceComparison,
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
  const refill = variantsFor([
    { size: "240 ml Refill", price: 34, store: "A" },
    { size: "240 ml", price: 39, store: "A" },
  ]);
  assert.deepEqual(sizeOptions(refill), ["240 ml", "240 ml Refill"]);
  assert.equal(refill[0].price, 34);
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

test("Tied stores share a line and don't imply a saving against a third store", () => {
  const offers = ["A", "B", "C"].map((store) => ({
    store,
    date: "2026-12-13",
    price: store === "C" ? 35 : 34,
    history: [["2026-12-12", 34]],
  }));
  const { lines } = priceTimeline(offers, 0);
  assert.equal(lines.length, 2);
  assert.deepEqual(lines[0].stores, ["A", "B"]);
  assert.equal(priceComparison(lines, 1).gap, 0);
  assert.equal(priceComparison(lines, 1).count, 3);
});
test("Missing observations break a store's line and never count toward a saving", () => {
  const { lines } = priceTimeline(
    [
      { store: "A", date: "2026-12-13", price: 30, history: [["2026-12-11", 31]] },
      { store: "B", date: "2026-12-13", price: 30, history: [["2026-12-12", 32]] },
    ],
    0,
  );
  assert.deepEqual(
    lines.map((l) => l.values),
    [
      [31, null, 30],
      [null, 32, 30],
    ],
  );
  assert.equal(priceComparison(lines, 1).gap, null);
  assert.equal(priceComparison([lines[1]], 0), null);
});
test("A short window with one observation has no invented earlier quotes", () => {
  const offers = [
    { store: "A", date: "2026-12-13", price: 30 },
    { store: "B", date: "2026-12-01", price: 25 },
  ];
  assert.equal(priceTimeline(offers.slice(0, 1), 0), null);
  const { lines, dates } = priceTimeline(offers, 7);
  assert.deepEqual(dates, ["2026-12-13"]);
  assert.equal(lines.length, 1);
  assert.equal(priceComparison(lines, 0).gap, null);
});
test("Savings use the next cheapest observed store that day, to the cent", () => {
  const { lines } = priceTimeline(
    [
      { store: "A", date: "2026-12-13", price: 229.99, history: [["2026-12-12", 260]] },
      { store: "B", date: "2026-12-13", price: 330, history: [["2026-12-12", 220]] },
      { store: "C", date: "2026-12-13", price: 238.11, history: [["2026-12-12", 259]] },
    ],
    30,
  );
  assert.equal(priceComparison(lines, 0).store, "B");
  assert.deepEqual(priceComparison(lines, 1), { store: "A", price: 229.99, next: "C", gap: 8.12, count: 3 });
});

test("shopping actions reflect distinct stores for the selected size", () => {
  assert.equal(shopLabel(undefined), "Where to buy");
  assert.equal(shopLabel(product.variants.find((v) => v.size === "50 ml")), "View price");
  assert.equal(shopLabel(product.variants.find((v) => v.size === "100 ml")), "Compare prices");
  const row = { size: "50 ml", store: "A", price: 30 };
  assert.equal(shopLabel(variantsFor([row, row])[0]), "View price");
});
