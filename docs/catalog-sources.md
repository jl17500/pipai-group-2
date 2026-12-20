# Catalog sources

The app lists 8,236 products across 13 categories, including 491 body washes, 485 deodorants and antiperspirants, 483 shampoos and 388 laundry products.

## Amazon care listings

[Amazon care](../catalog/amazon_care.json) contains the 3,877 rows from `scentbook_new_products.csv` in their original order. Each ID uses the Amazon parent ASIN. The public rating and review count cover the whole listing and may include other sizes or scents. The file supplies no tracked prices or price history.

The [care ledger](../catalog/care_sources.csv) records the listing URLs and photo decisions under `amazon-care`. The source supplied 3,769 main photos and 108 alternates. For those 108, we compared the product label and format with the images for the same parent ASIN in [Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023). We switched 104 to the main listing photo. Four alternates show the product more clearly than the main photo, which includes a box or multipack. These are Carolina Herrera Good Girl, both Bela soaps and Jean Paul Gaultier Le Male balm.

The original Mama Bee Belly Butter photo returned 404. Its replacement comes from the [Burt’s Bees Mama collection](https://www.burtsbees.com/shop-all/mama-bee/) and shows the 6.5 oz jar. The other care thumbnails use the previously selected photos.

Run `python docs/studio/build.py` after building the frontend. The photo review kit marks the 108 decisions as verified. Other images remain subject to review. Remote images can change.

## December 19 brand additions

The December 19 additions brought body washes from 103 to 166, deodorants and antiperspirants from 103 to 177, and perfumes from 1,311 to 1,354.

[Public product records](../catalog/additions.json) cover 170 Old Spice products, 14 method body washes and 42 fragrances from other brands. The [Old Spice directory](https://oldspice.com/old-spice/) listed 186 products. We included aftershave, bar soaps and hair styling products and left out five bundles and eleven repeats or alternate sizes. Seasonal products may no longer be for sale. People can still rate a scent they remember.

Each record has a stable ID and a brand page. The image field points to the product photo. Where it differs, imageSource identifies the page that provided it. The new photos rely on external hosts. Check image permissions and packaging before publishing. The [care ledger](../catalog/care_sources.csv) records the care products under the brand-review batch. We assigned broad scent families and search tags from product names and descriptions. A general tag such as fresh means the available description was limited. These tags cannot establish ingredients, availability or price.

A person can give Fiji body wash and Fiji deodorant different ratings. They share a scent group so a recommendation batch can show only one. Perfume audience labels describe how products are marketed and can be used to filter results. The new perfumes use their published notes to estimate a family mix. They have no private research notes, store prices or imported review scores.

See the [December 16 catalog expansion](../research/INTAKE.md) for the previous 859 care and laundry products. The figures below describe the original intake.

## Scentbook product intake · December 13, 2026

The catalog includes 254 items across eight categories outside perfume and candles. The original 67 IDs still identify the same products and variants. The 187 additions include 14 Tide products. Brands were selected for familiarity and gaps in coverage. Product order is editorial and does not imply a sales ranking.

## Reading the files

- care-audit.csv covers the 67 original products. Compare previous_tags with the current normalized notes. Check availability at the source before shopping.
- new-products.csv lists the 187 additions. collection.csv is a 36-row subset covering the original shampoo, body wash, lotion and oil targets. Avoid counting those 36 twice.
- care-catalog.csv combines both batches. coverage.csv includes perfume and candles as well.
- In the repository, catalog/care.json supplies product data, catalog/care_sources.csv records the provenance, and catalog/offers.json holds selected store price observations. Run python docs/studio/build.py to regenerate the review kit.

## What was checked

The source URL points to the manufacturer. For Shopify feeds we checked the product and selected variant against brand catalog data and the variant ID in the product page. We checked that candidate image files decoded, reviewed thumbnails and excluded duplicate variants. Brand photos are remote references. Rights for republication have not been established.

Scent families are editorial. The source_terms column records terms before normalization, including aliases such as santal and sandalwood. Product and variant names sometimes supply the only scent clues. Treat those as weaker evidence than a fragrance description. Names like Tide Original identify a scent without specifying ingredients. Manufacturer availability, price and review totals can change. An empty value means unknown. Prices in the research files use the listed currency. The app displays USD offers only.

The optional average and reviewCount columns are published product-level review statistics from Tide. They can reflect cleaning performance and other factors. They are excluded from scent training. No new individual user labels were obtained.

## Next review

candidate_parent_asin identifies a possible title match from the UCSD Amazon Reviews 2023 Beauty and Personal Care and All Beauty metadata. These are leads only. Verify size, exact scent, formula year, pack and child variant before joining any review. No candidate was imported as a confirmed identity. Collect the shopper's own scent rating after use.
