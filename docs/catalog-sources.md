See the [December 16 catalog expansion](../research/INTAKE.md) for the current 859 care and laundry products. The figures below describe the original intake.

# Scentbook product intake · December 13, 2026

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
