// Compare two pairs, then merge the two sorted lists. A comparison is only
// asked if its answer isn't already implied by previous choices.
export function compareFour(picks) {
  const order = (a, b, winner) => (winner === a ? [a, b] : [b, a]);
  if (!picks.length) return { pair: [0, 1] };
  if (picks.length === 1) return { pair: [2, 3] };
  const left = order(0, 1, picks[0]),
    right = order(2, 3, picks[1]),
    ranked = [];
  while (left.length && right.length) {
    const winner = picks[2 + ranked.length];
    if (winner === undefined) return { pair: [left[0], right[0]] };
    ranked.push((winner === left[0] ? left : right).shift());
  }
  return { ranked: [...ranked, ...left, ...right] };
}

export const families = ["fresh", "floral", "woody", "sweet"];
export function tiedFamilies(grids, completed) {
  const totals = families.map((_, i) =>
    grids.reduce((sum, [grid, , options]) => sum + completed[grid + "_" + options[i][0]], 0),
  );
  return families.filter((_, i) => totals[i] === Math.min(...totals));
}
