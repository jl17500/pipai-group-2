# Scentbook catalog expansion · December 16, 2026

The local catalog grew from 3,528 to 4,133 items. The original 254 care and laundry IDs remain intact. Perfume and candle listings were unchanged. The 605 additions come from 331 Amazon parent listings and 274 brand variants. No quiz or model weights changed.

| Category | Before | Amazon | Brand | Now |
|---|---:|---:|---:|---:|
| Shampoo | 43 | 29 | 33 | 105 |
| Conditioner | 20 | 32 | 57 | 109 |
| Body wash | 38 | 27 | 38 | 103 |
| Body lotion | 45 | 26 | 41 | 112 |
| Oil | 45 | 58 | 8 | 111 |
| Deodorant | 21 | 26 | 56 | 103 |
| Body mist | 11 | 56 | 41 | 108 |
| Laundry | 31 | 77 | 0 | 108 |
| **Total** | **254** | **331** | **274** | **859** |

## How we chose products

We scanned 1,028,914 Beauty and Personal Care and 797,563 Health and Household metadata rows from Amazon Reviews 2023. The local rules filter by title, rating count, brand and available scent evidence. They reject ambiguous combinations, known split listings and explicit fragrance-free products for this scented shortlist. Where several listings share a brand, category and extracted notes, the script favors agreement between the scent field and title, then higher rating counts. This can miss distinct formulas.

The shortlist has 180 entries per category. The first 70% favor high rating counts. The next group requires 50–1,500 ratings and an average of at least 4.4. We rank that group by adding the equivalent of 50 category-average ratings before calculating the mean. Remaining spaces go to the highest-count unused listings. The approved Amazon set contains 259 high-volume picks, 65 moderately reviewed high scorers and 7 remaining picks. Rating count is a proxy for familiarity. We have no sales ranking.

We reviewed titles, scent evidence and thumbnail sheets before selecting products. Of 1,440 candidate Amazon images, 1,439 met the decoding and size checks. The failed candidate stayed out. We also reviewed cached brand feeds from December 13, using variant-specific store links. Product pages, stock, prices and photo rights still require separate checks before commercial release. Historical Amazon stars can cover several scents and sizes. Product pages label these as all variants. We imported no prices.

The review queue contains 1,109 unselected Amazon candidates, including possible duplicates and mismatches. A cached image flag only confirms a file is present. Check the scent, form, exact variant, image, availability and existing catalog before adding any row.

## What we learned from reviews

The prior private sample has 34,251 scent sentences across 2,630 Amazon parent listings, with up to 15 distinct reviewers per parent. We grouped them into 4,366 parent and child ID pairs. A conservative phrase filter marked 13,916 positive and 738 negative, leaving 19,597 undecided. These are unvalidated signals. The skew and ambiguity make them unsuitable as direct training targets.

For the 331 new listings, 118 had sample evidence with only one child observed. In 88 of those, child and parent IDs were identical. The review signals CSV counts opinions only for those 88 listings, covering 1,223 sentences. More variants may exist. The other products have catalog evidence but lack this level of review matching. No raw reviews, reviewer identifiers or private matching keys are included.

## Recommendation check

We replayed 288 simulated quiz profiles with bundled data, comparing 1,440 top-five slots. The standard ranking showed 161 distinct products, up from 153. Conditioner rose from 5 slots to 72 and body mist rose from 31 to 65. Oils fell from 215 to 110. Distinct first choices stayed at 46. The standard method still returned no candles. With the optional fourth-pick rule, candle slots fell from 75 to 39 as other products competed for that spot. The separate exclusion check returned zero violations for 287 targeted cases. The local preview also uses optional perfume notes, so its exact picks can differ.

These results measure exposure. We need prospective human ratings to measure accuracy. Prioritize checking the candle gap and validating negative scent examples before fitting another model.

## Reproduce locally

The app reads catalog/care.json directly. The source trail is in catalog/care_sources.csv and research/intake_decisions.csv. The approved list captures human decisions the script cannot reproduce automatically. Export the approved CSV from a clean checkout using the following command.

    python research/intake_report.py data/report

To regenerate the shortlist, follow RECOVERY.md for the private inventory and review sample. The script expects data/study/catalog.jsonl, data/recovered/*.jsonl.gz and data/sampling/private-sample.jsonl. Keep these outside version control. Save the two metadata archives under data/expansion/ using the filenames Beauty_and_Personal_Care.gz and Health_and_Household.gz.

- [Amazon Reviews 2023 Beauty and Personal Care metadata](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_Beauty_and_Personal_Care.jsonl.gz)
- [Amazon Reviews 2023 Health and Household metadata](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_Health_and_Household.jsonl.gz)

Run from the repository root with PYTHONPATH set to the repository root. No paid API is required.

    python research/intake_metadata.py data/expansion data/study/catalog.jsonl
    python research/child_evidence.py data
    python research/expand_care.py
    python research/intake_report.py data/report
    python -m unittest discover -s research

The report includes the queue and aggregate signals when the private ranking outputs are present. The optional local perfume note cache is tied to the catalog hash. Regenerate it with python -m tools.evaluation.cold_start_audit --perfumes and the separate kaggle_products.csv file if using that experiment.
