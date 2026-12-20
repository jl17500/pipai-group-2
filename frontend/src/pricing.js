export const money = (amount) =>
  amount.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: Number.isInteger(amount) ? 0 : 2,
  });

export function variantsFor(offers = []) {
  return [...new Set(offers.map((o) => o.size))]
    .map((size) => {
      const rows = offers.filter((o) => o.size === size).sort((a, b) => a.price - b.price);
      return { size, rows, price: rows[0].price, stores: new Set(rows.map((o) => o.store)).size };
    })
    .sort((a, b) => b.stores - a.stores || a.price - b.price);
}

// Order the buttons independently of the preferred size for store comparisons.
function volume(label) {
  const quantity = parseFloat(label.split(" · ").at(-1));
  if (/gallon/i.test(label)) return (quantity || 1) * 3785.41;
  if (!Number.isFinite(quantity)) return Infinity;
  if (/liter/i.test(label)) return quantity * 1000;
  if (/oz/i.test(label)) return quantity * 29.5735;
  return quantity;
}

export function sizeOptions(variants) {
  // At equal volume, "240 ml" precedes "240 ml Refill" even when the refill costs less.
  return variants.map((v) => v.size).sort((a, b) => volume(a) - volume(b) || a.localeCompare(b));
}

export const noBudget = { min: "", max: "" };
export const invalidBudget = ({ min, max }) => max !== "" && Number(min) > Number(max);
export const hasBudget = ({ min, max }) => min !== "" || max !== "";

export function priced(items, budget, compare = false, order = "") {
  const sorted = order === "price" || order === "high";
  if (!hasBudget(budget) && !compare && !sorted) return items;
  const results = items.flatMap((p) => {
    const eligible = p.variants.filter(
      (v) =>
        (!compare || v.stores > 1) &&
        v.price >= Number(budget.min) &&
        (budget.max === "" || v.price <= Number(budget.max)),
    );
    if (!eligible.length) return compare || hasBudget(budget) ? [] : [p];
    const deal = eligible.reduce((best, v) => (v.price < best.price ? v : best));
    return [{ ...p, deal }];
  });
  if (sorted)
    results.sort((a, b) =>
      a.deal && b.deal
        ? (a.deal.price - b.deal.price) * (order === "high" ? -1 : 1)
        : Number(!!b.deal) - Number(!!a.deal),
    );
  return results;
}

export function forLess(products, item, variant) {
  if (!variant || !/^\d+(\.\d+)?\s*(ml|fl\.?\s*oz\.?|oz\.?|g|liter)$/i.test(variant.size)) return [];
  const key = (size) => size.toLowerCase().replace(/\s/g, "");
  const seen = new Set([item.scentGroup ?? item.id]);
  return products
    .flatMap((p) => {
      if (p.category !== item.category || p.id === item.id || p.name === item.name) return [];
      const deal = p.variants.find(
        (v) => key(v.size) === key(variant.size) && v.price <= variant.price * 0.9,
      );
      if (!deal) return [];
      const shared = p.notes.filter((note) => item.notes.includes(note));
      return shared.length >= 2 ? [{ p, deal, shared }] : [];
    })
    .sort((a, b) => b.shared.length - a.shared.length || a.deal.price - b.deal.price)
    .filter(({ p }) => {
      const group = p.scentGroup ?? p.id;
      if (seen.has(group)) return false;
      seen.add(group);
      return true;
    })
    .slice(0, 2);
}

// Compare the cheapest same-size offer on each observed date.
// Store list prices describe discounts, not historical observations.
export function priceHistory(offers) {
  const byDate = new Map();
  for (const offer of offers) {
    for (const [date, price] of [...(offer.history || []), [offer.date, offer.price]]) {
      byDate.set(date, Math.min(price, byDate.get(date) ?? Infinity));
    }
  }
  const points = [...byDate].sort(([a], [b]) => a.localeCompare(b));
  return points.length < 2 ? null : points;
}

// Five evenly spaced, rounded dollar ticks with space around a flat series.
export function priceScale(points) {
  const prices = points.map(([, price]) => price);
  const high = Math.max(...prices);
  const low = Math.min(...prices);
  const target = Math.max((high - low) / 3, high / 30, 0.01);
  const unit = 10 ** Math.floor(Math.log10(target));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * unit).find((n) => n >= target);
  const center = Math.max(2, Math.round((high + low) / (2 * step)));
  return [2, 1, 0, -1, -2].map((offset) => Number(((center + offset) * step).toFixed(2)));
}

// Count calendar days inclusively, ending on the most recent observation.
export function priceWindow(history, days) {
  const end = history.at(-1)[0];
  const start = days
    ? new Date(Date.parse(end) - (days - 1) * 86400000).toISOString().slice(0, 10)
    : history[0][0];
  return { start, end, points: history.filter(([date]) => date >= start) };
}

// A variant's rows are already restricted to one exact size. Keep each store's
// observations so a change in which retailer is cheapest doesn't become a
// fictitious discount at a particular store.
export function priceTimeline(offers, days) {
  const history = priceHistory(offers);
  if (!history) return null;
  const { points, start, end } = priceWindow(history, days);
  const dates = points.map(([date]) => date);
  const series = offers
    .map(({ store, price, date, history = [] }, index) => {
      const prices = new Map([...history, [date, price]]);
      return { store, index, values: dates.map((d) => prices.get(d) ?? null) };
    })
    .filter((row) => row.values.some((price) => price !== null));
  // Collapse exactly matching histories into one line, including matching gaps.
  const groups = new Map();
  for (const row of series) {
    const key = JSON.stringify(row.values);
    if (!groups.has(key)) groups.set(key, { ...row, stores: [] });
    groups.get(key).stores.push(row.store);
  }
  return { dates, start, end, points, lines: [...groups.values()] };
}

// Only compare shops observed on the selected date. Use integer cents, and
// don't claim savings if two retailers already tie for the lowest offer.
export function priceComparison(lines, index) {
  const rows = lines
    .flatMap(({ stores, values }) =>
      values[index] == null ? [] : stores.map((store) => ({ store, price: values[index] })),
    )
    .sort((a, b) => a.price - b.price);
  if (!rows.length) return null;
  const [best, next] = rows;
  const gap = next ? (Math.round(next.price * 100) - Math.round(best.price * 100)) / 100 : null;
  return { ...best, gap, next: next?.store, count: rows.length };
}

export function shopLabel(variant) {
  if (!variant?.rows?.length) return "Where to buy";
  return variant.stores > 1 ? "Compare prices" : "View price";
}
