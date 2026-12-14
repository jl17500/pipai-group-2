// Illustrations for the note gallery, separate from product photography and quiz tiles.
const groups = {
  core: "woody|fruity|sweet|citrus|aromatic|floral|warm spicy|vanilla|powdery|white floral|fresh|amber|fresh spicy|green|musky|aquatic|rose|smoky|earthy|coconut|lavender|patchouli|coffee|leather|tropical",
  accents:
    "caramel|tuberose|animalic|oud|ozonic|marine|yellow floral|soft spicy|lactonic|iris|balsamic|honey|cinnamon|almond|violet|jasmine|nutty|aldehydic|bergamot|sandalwood|herbal|tobacco|mossy|mint|salty",
  botanicals:
    "cedar|cherry|chocolate|cacao|anis|rum|eucalyptus|dragon fruit|whiskey|pistachio|grapefruit|lime|vetiver|pear|basil|mandarin|hinoki|saffron|plum|orange blossom|neroli|cypress|geranium|rosemary|sea salt",
  garden:
    "lily|champagne|sand|metallic|gardenia|ylang ylang|ocean air|pink peppercorn|ginger|mango|orange|juniper|shea|sage|mineral|berry|strawberry|marshmallow|incense|tea tree|passionfruit|guava|pineapple|vanilla orchid|apple",
  orchard:
    "pine|linen|lilac|tea|yuzu|rose hips|chamomile|rose water|tulips|aloe|rain|cocoa|white tea|black pepper|oak|cherry blossom|orchid|cocoa butter|red berries|peony|cucumber|lemon|sweet rice milk|cardamom|beeswax",
  rare: "palo santo|driftwood|apricot|pomegranate|cassis|plum blossom|tiare flower|starfruit|hibiscus|orange zest|sugar|watermelon|kiwi|macadamia nut|banana leaf|benzoin|narcissus|lily of the valley|lemongrass|wildflowers|green apple|blood orange|freesia|balsam fir|citron",
  textures:
    "wild flower|spring meadow|clean|green tea|lemon verbena|tea rose|cashmere||magnolia|litsea cubeba|fresh scent|daybreak fresh|fresh botanical|water|april fresh|orchard fruits|dark fruits|rose oil|refreshing breeze|clean breeze|moss|white lily||spice|",
  extras:
    "sour|vodka|savory|conifer|camphor|lychee|peach|white florals|spicy|white flower|airy|fresh burst|clean burst|tide original|spring & renewal|sakura blossom",
};
const photos = new Map();
for (const [group, names] of Object.entries(groups)) {
  names.split("|").forEach((name, i) => {
    if (name) photos.set(name, `/scents/${group}-${String(i).padStart(2, "0")}.webp`);
  });
}
photos.set("star anise", photos.get("anis"));
photos.set("evergreen cypress", photos.get("cypress"));

export const notePhoto = (label) => photos.get(label.trim().toLowerCase());
