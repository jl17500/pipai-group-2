import { forLess, variantsFor } from "./pricing.js";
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
  soap: "Bar soap",
  aftershave: "Aftershave",
  styling: "Hair styling",
};

const searchTerms = {
  laundry: "detergent",
  wash: "shower gel bodywash body washes",
  perfume: "cologne colognes colones",
  deodorant: "deodorants deoderant",
  aftershave: "after shave",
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
      const aliases = searchTerms[p.category];
      const search = normalize(
        [brand, name, p.name, categories[p.category], aliases, ...(p.aliases || []), p.family, ...p.notes].join(" "),
      );
      const variants = p.offers?.length ? variantsFor(p.offers) : [];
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

// Only the unfiltered log uses these examples. Each round starts with a
// different category, and the full catalog stays searchable for edits.
const familiar = [
  "old-spice-236", "care-tide-original", "care-amz-B0C6H24TP3",
  "care-pantene-rose", "B083GNLFD9", "care-method-pure-peace",
  "care-538465337388", "care-gain-original", "old-spice-54",
  "care-herbal-rose", "care-6562357117030", "care-amz-B0846GC23M",
];

export function suggestedScents(products, byId, rated) {
  const start = Object.keys(rated).length % familiar.length;
  const rotation = [...familiar.slice(start), ...familiar.slice(0, start)];
  const first = rotation.map((id) => byId[id]).filter((p) => p && !rated[p.id]);
  const shown = new Set(first.map((p) => p.id));
  return first.concat(products.filter((p) => !rated[p.id] && !shown.has(p.id)));
}

export function search(products, query, category = "all", family = "") {
  const text = normalize(query).replace(/\blv\b/g, "louis vuitton");
  const terms = text ? text.split(" ") : [];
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
  return (2 * common) / Math.max(1, a.notes.length + b.notes.length) + (a.family === b.family ? 0.35 : 0);
}

const line = (p) => p.scentGroup ?? p.id;

function seenLines(products, profile, includeMatches) {
  const seen = new Set([
    ...profile.ratings.map((r) => r.id),
    ...(profile.swapped || []),
    ...(includeMatches ? (profile.matches || []).map((m) => m.id) : []),
  ]);
  return new Set(products.filter((p) => seen.has(p.id)).map(line));
}

export function recommendations(products, item, variant, profile) {
  const used = seenLines(products, profile, false);
  used.add(line(item));
  const excluded = new Set(profile.excludedIds);
  const pool = products.filter((p) => !excluded.has(p.id) && !used.has(line(p)) && p.name !== item.name);
  const cheaper = forLess(pool, item, variant);
  for (const { p } of cheaper) used.add(line(p));

  // Scent similarity comes first. Personal predictions break ties rather
  // than promoting unrelated products with a high predicted rating.
  const compare = bestMatch(profile);
  const ranked = pool
    .map((p) => ({ p, overlap: similarity(item, p) }))
    .filter(({ overlap }) => overlap > 0)
    .map(({ p, overlap }) => ({ p, score: overlap + (p.category === item.category ? 0.25 : 0) }))
    .sort((a, b) => b.score - a.score || compare(a.p, b.p));
  const similar = [];
  for (const { p } of ranked) {
    if (used.has(line(p))) continue;
    used.add(line(p));
    similar.push(p);
    if (similar.length === 4) break;
  }
  return { cheaper, similar };
}

export function scoreFor(profile, p) {
  return profile.personal?.[p.id] ?? profile.estimates?.[p.id] ?? profile.estimates?.[p.mix];
}

export function bestMatch(profile) {
  return (a, b) => (scoreFor(profile, b) ?? 0) - (scoreFor(profile, a) ?? 0);
}

export function personalPicks(products, profile, category) {
  const seen = seenLines(products, profile, true);
  const excluded = new Set(profile.excludedIds);
  const used = new Set();
  return products
    .filter(
      (p) =>
        !excluded.has(p.id) &&
        !seen.has(line(p)) &&
        (category === "all" || category === p.category) &&
        (category !== "all" || !profile.family || !p.mix) &&
        scoreFor(profile, p) > (profile.family ? 3 : 4),
    )
    .sort((a, b) => bestMatch(profile)(a, b) || favoriteCount(profile, b) - favoriteCount(profile, a))
    .filter((p) => {
      if (seen.has(line(p)) || (category === "all" && used.has(p.category))) return false;
      seen.add(line(p));
      used.add(p.category);
      return true;
    })
    .slice(0, 5);
}

// Use literal overlap only. A shared family is not evidence of a specific note.
const exactChoices = {
  clean_linen: ["linen", "clean linen"],
  fresh_flowers: ["floral"],
  leather: ["leather"],
  coconut: ["coconut"],
  air_after_rain: ["rain"],
  spring_garden: ["spring garden"],
  cabin_wood_fire: ["wood fire"],
  bakery: ["bakery"],
  bergamot_lemon: ["bergamot", "lemon"],
  rose_peony: ["rose", "peony"],
  cedar_sandalwood: ["cedar", "sandalwood"],
  vanilla_tonka: ["vanilla", "tonka", "tonka bean"],
};

function favoriteCount(profile, p) {
  return (profile.firstChoices || []).filter((key) =>
    exactChoices[key]?.some((note) => p.notes?.includes(note)),
  ).length;
}

export function matchReason(profile, product) {
  for (const option of profile.firstChoices || []) {
    const note = exactChoices[option]?.find((n) => product.notes.includes(n));
    if (note === "floral") return "You picked fresh flowers first. This scent has floral notes.";
    if (note) return "One of your top picks included " + note + ".";
  }
  if (profile.family && profile.family === product.family)
    return "This scent fits your " + product.family + " scent family.";
  return "";
}
