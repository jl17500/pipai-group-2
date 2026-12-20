import packaging from "./packaging.json" with { type: "json" };
import thumbnails from "./thumbnailTints.json" with { type: "json" };

// Neutral packaging picks up the first recognizable scent note.
const noteColors = new Map();
for (const [color, notes] of [
  ["#cfb6e6", "lavender|lilac|iris|violet|orchid|plum"],
  ["#eeb5cc", "floral|rose|peony|cherry blossom|rose water|sakura blossom|powdery"],
  ["#f1a8ad", "cherry|berry|strawberry|pomegranate|fruity"],
  ["#fad696", "citrus|lemon|bergamot|honey|yellow floral|amber"],
  ["#f8bb97", "orange|tropical|grapefruit|mandarin|peach|warm spicy|caramel"],
  ["#e9d6b5", "vanilla|coconut|white floral|almond|musky|jasmine|sweet"],
  ["#d6bb9e", "woody|sandalwood|smoky|oud|leather|coffee|cedar|earthy|patchouli"],
  ["#b4d69d", "green|herbal|aromatic|tea tree|rosemary|lime|pear|fresh spicy"],
  ["#a5dcd0", "mint|eucalyptus|aloe|cucumber"],
  ["#adcee7", "fresh|aquatic|marine|salty|ozonic|linen|sea salt"],
]) {
  for (const note of notes.split("|")) noteColors.set(note, color);
}

export function productTint(p) {
  return packaging[p.id] || thumbnails[p.id] ||
    p.notes?.map((note) => noteColors.get(note.toLowerCase())).find(Boolean) ||
    noteColors.get(p.family) || "#ddd8d2";
}

// The original Michael Kors listing supplied a "23" bottle.
// https://www.fragrancex.com/products/michael-kors/michael-kors-perfume
const correctedPhotos = {
  B000GHVK9M: "https://img.fragrancex.com/images/products/parent/medium/939w.jpg",
};

export function photoSources(p, cutout) {
  // The listing for this candle shows a tote bag.
  if (p.id === "B005OTXMWU") return [];
  // This collection has one thumbnail per parent. Keep its existing scent
  // colors without shipping a second list of thousands of IDs in the bundle.
  const care = p.amazonParent && p.id === "care-amz-" + p.amazonParent;
  const local = cutout || (Object.hasOwn(thumbnails, p.id) && `/photos/${p.id}.webp`)
    || (care && `/care/${p.amazonParent}.webp`);
  const original = correctedPhotos[p.id] || p.image || (p.photo && `https://m.media-amazon.com/images/I/${p.photo}`);
  return [local, original].filter(Boolean);
}
