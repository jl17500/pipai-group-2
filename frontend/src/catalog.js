import { variantsFor } from "./pricing.js";
// The position of each illustration in the four-by-four product sheet.
const featured = [
  ["B0C4CG4NCZ", "Byredo", "Bal d’Afrique"],
  ["B001DTSDEM", "Diptyque", "Roses"],
  ["B0B8V1FD2D", "Chanel", "Coco Mademoiselle"],
  ["B00XYM5Q2I", "Tom Ford", "Oud Wood"],
  ["B07DFC7RBL", "Le Labo", "Bergamote 22"],
  ["B099CR674S", "Voluspa", "French Cade Lavender"],
  ["B083GNLFD9", "Dior", "Sauvage Eau de Parfum"],
  ["B000VWP3GS", "Marc Jacobs", "Daisy"],
  ["B086H7JC8V", "Tom Ford", "Lost Cherry"],
  ["B000S95R74", "Diptyque", "Figuier"],
  ["B0BSKQJ9WC", "Maison Francis Kurkdjian", "Baccarat Rouge 540"],
  ["B01AXR1MLK", "Yves Saint Laurent", "Black Opium"],
  ["B07FJCK63T", "Versace", "Bright Crystal"],
  ["B00NX64AF4", "Jo Malone", "Wood Sage & Sea Salt"],
  ["B08RP96KFQ", "Viktor & Rolf", "Flowerbomb"],
  ["B00APOPOKC", "Byredo", "Gypsy Water"],
];

const order = [
  "B0C4CG4NCZ",
  "care-4439539646534",
  "care-538465337388",
  "care-10186803052874",
  "care-tide-original",
  "B001DTSDEM",
  "care-6630346915889",
  "B0B8V1FD2D",
  "care-6562357117030",
  "B00XYM5Q2I",
  "care-7306028351671",
  "B099CR674S",
  "care-6709437694022",
  "B07DFC7RBL",
  "care-9072936747258",
  "B000VWP3GS",
  "care-herbal-rose",
  "care-dove-uplift",
  "care-nivea-blossom",
  "care-gain-original",
  "care-pantene-rose",
  "care-tide-pods",
  ...featured.map(([id]) => id),
];

export const categories = {
  all: "All",
  perfume: "Perfume",
  shampoo: "Shampoo",
  lotion: "Body lotion",
  oil: "Oil",
  wash: "Body wash",
  candle: "Candle",
  mist: "Body mist",
  conditioner: "Conditioner",
  deodorant: "Deodorant",
  laundry: "Laundry",
};

export function normalize(text) {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f’']/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

export function catalog(rows) {
  return rows
    .map((p) => {
      const tile = featured.findIndex(([id]) => id === p.id);
      const pos = order.indexOf(p.id);
      const brand = featured[tile]?.[1] || p.brand || p.store;
      const prefix = brand && p.name.toLowerCase().startsWith(brand.toLowerCase() + " ") ? brand.length : 0;
      const name =
        featured[tile]?.[2] ||
        p.name
          .slice(prefix)
          .trim()
          .replace(/^[-–—]+ */, "") ||
        p.name;
      const aliases = p.category === "laundry" ? "detergent" : p.category === "wash" ? "shower gel" : "";
      const search = normalize(
        [brand, name, p.name, categories[p.category], aliases, p.family, ...p.notes].join(" "),
      );
      const variants = variantsFor(p.offers);
      return {
        ...p,
        brand,
        name,
        tile,
        search,
        variants,
        deal: variants[0],
        priority: pos < 0 ? (p.brand ? 100 : 200 - (p.average || 0)) : pos,
      };
    })
    .sort((a, b) => a.priority - b.priority);
}

export function search(products, query, category = "all", family = "") {
  const text = normalize(query).trim();
  const terms = text.split(" ");
  const results = products.filter(
    (p) =>
      (category === "all" || p.category === category) &&
      (!family || p.family === family) &&
      terms.every((t) => p.search.includes(t)),
  );
  // Give complete names precedence over accidental substrings, e.g. Tide vs High Tides.
  if (!text || !results.some((p) => p.brand && normalize(p.brand).trim() === text)) return results;
  return results.filter((p) => (" " + p.search + " ").includes(" " + text + " "));
}

// Scent overlap is a browsing aid, separate from the survey model's predictions.
function similarity(a, b) {
  const common = a.notes.filter((n) => b.notes.includes(n)).length;
  return (2 * common) / (a.notes.length + b.notes.length) + (a.family === b.family ? 0.35 : 0);
}

export function alternatives(products, item) {
  return products
    .filter((p) => p.id !== item.id && p.name !== item.name)
    .map((p) => ({ p, score: similarity(item, p) + (p.category === item.category ? 0.25 : 0) }))
    .sort((a, b) => b.score - a.score)
    .slice(0, 4)
    .map((r) => r.p);
}

export function scoreFor(profile, p) {
  return profile.personal?.[p.id] ?? profile.estimates?.[p.mix ?? p.id];
}

export function bestMatch(profile) {
  return (a, b) => (scoreFor(profile, b) ?? 0) - (scoreFor(profile, a) ?? 0);
}

export function personalPicks(products, profile, category) {
  const seen = new Set([
    ...profile.ratings.map((r) => r.id),
    ...(profile.matches || []).map((m) => m.id),
    ...(profile.swapped || []),
  ]);
  const used = new Set();
  return products
    .filter(
      (p) =>
        !seen.has(p.id) &&
        (category === "all" || category === p.category) &&
        (!profile.family || !p.mix) &&
        scoreFor(profile, p) > (profile.family ? 3 : 4),
    )
    .sort(bestMatch(profile))
    .filter((p) => {
      if (category === "all" && used.has(p.category)) return false;
      used.add(p.category);
      return true;
    })
    .slice(0, 5);
}
