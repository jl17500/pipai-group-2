# Scentbook | Duet handoff review

**Keep the catalog pipeline. Keep v3 experimental.** The supplied file fills important coverage gaps, especially in hair care and laundry. The next data run should preserve repeat reviewers so we can test whether knowing a person's tastes improves their recommendations.

## What I reproduced

I ran the supplied adapter and Step 6 fit in isolation. The adapter reproduced the 3,274 existing perfume and candle rows and their listing values. The evaluation CSV matched the supplied results. The archive omits the raw Amazon streams and some intermediate review text files, so this reproduces the fit from processed inputs. It does not independently verify every sentiment label or the entire collection run.

| Prediction task | Best baseline RMSE | Shared model RMSE | Improvement and 95% interval |
|---|---:|---:|---:|
| New user, mostly known products | 1.1215 | 1.1212 | +0.0003 [−0.0001, +0.0006] |
| Returning user | 0.9883 | 0.9883 | 0.0000 [−0.0013, +0.0014] |
| New user and new product | 1.2136 | 1.2094 | +0.0041 [+0.0004, +0.0075] |

Lower RMSE means smaller errors on the inferred 1–5 scent scale. The baselines use popularity, popularity adjusted for a person's typical rating, and category average respectively. The last result is promising but below the handoff's 0.02 improvement target. V3 scores care products from their attributes and optional review history. It takes no quiz answers. This experiment cannot validate the app's quiz-based match percentages.

## Why repeat reviewers matter

Step 1 reports 57,264 people with at least two smell mentions. Step 3 then takes up to 30 reviews per product by helpful votes and text length. That favors readable reviews, but can break a person's history across products. The 15-sentence sample was for labeling products, a different task.

- Of 92,617 reviews, 82,148 have inferred scent opinions. Filtering to the model's eligible products leaves 72,048 ratings from 67,907 people. These are opinions inferred from review text, not direct user ratings of smell.
- 64,884 people have a single usable rating. Only 2,976 rated multiple distinct products and 2,127 span multiple categories. I found 62 extra rows for repeated user/product pairs.
- There was no reviewer overlap between the train and test sets. Of 13,581 held-out people, 608 have multiple ratings. Only 79 have at least three distinct products and differing ratings. The reported 60.86% pairwise accuracy compares two methods that both ignore personal history (step6_retrain.py, lines 295–301).
- Step 1's 11,795 overlaps count any qualifying legacy product review within the files scanned. An overlap alone does not establish a pair of usable scent opinions. Direct ID intersections of the fit sample with the available cleaned perfume and candle files were 68 and 106 respectively. Those groups may overlap.

**Next experiment** — Split by person before extracting features from reviews, so held-out opinions cannot inform product labels. Group sibling variants by parent for the new-product test. Deduplicate each person/product pair, retain repeat reviewers within and across categories, and reserve singletons for product averages. Use earlier history to predict two unseen products for the same person. Compare ranking against popularity and the existing quiz method where quiz data exists. Keep a separate time-based test on actual app ratings and log the prediction shown before each rating. Only deploy a change after a meaningful improvement on that test.

## Catalog decisions

The archive has 7,233 unique IDs. They include 3,274 legacy listings, 67 original care items and 3,892 Amazon records from 3,314 parents. The preview has 254 care items. Replacing it would lose 187 IDs and change notes on 61 shared IDs. Preserve preview IDs, images and ratings while reconciling exact variants. A union of IDs would overstate real product coverage.

| Amazon category | Rows with variants | Unscented | With scent aggregate | Shortlisted parents |
|---|---:|---:|---:|---:|
| Shampoo | 459 | 17 | 384 | 400 |
| Conditioner | 421 | 8 | 370 | 400 |
| Body wash | 522 | 35 | 454 | 400 |
| Lotion | 500 | 130 | 321 | 400 |
| Oils | 481 | 160 | 287 | 400 |
| Deodorant | 528 | 76 | 418 | 400 |
| Body mist | 458 | 2 | 420 | 368 |
| Laundry | 523 | 104 | 387 | 400 |
| Total | 3,892 | 532 | 3,041 | 3,168 |

- Keep the 532 unscented items available for explicit filtering and out of scent matching. Flag 17 additional scented records with zero family weight. Check unmapped notes such as musk. Renormalize the 101 small rounding differences. Do not guess unknown families.
- Across 195 parents, 773 records repeat a parent's review count. The 83 Tide rows illustrate coverage, without proving 83 distinct scents. Verify child scent and size before sharing a score or comparing prices. Only merge proven size or pack differences. Existing perfume and candle variant conflicts remain unverified without raw reviews.
- Of the 17 previous tentative Amazon links, only B09GK1N7KZ overlaps this selection. Its OSEA oil listing is 5 oz versus the preview's 9.6 fl oz. Keep all 17 unconfirmed. Absence from a capped selection does not rule out a match.
- The app retains the original catalog/listings.json layout and model row format. Preview catalog/care.json has optional scentLabel, average and reviewCount. The handoff uses separate shares, is_unscented and sentiment fields. Its new rows lack app images. Translate body mist, body wash and oils to mist, wash and oil when importing. Keep overall stars, inferred scent opinion and personal match separate.

## Independent label check

On 300 masked perfume cases, 223 hit the reference family when any tied prediction counted (74.3%). Equal credit of 1/k for a correct k-way tie yields 60.2%. Exactly 129 were correct single-family predictions (43.0% of all cases, with all ties scored zero). Under uniform random guessing with the same prediction set sizes, the any-hit reference is 34.1%, versus 25% for a single guess.

The 53/60 family matches were a second Claude pass. Human accuracy remains unknown. The blind-review CSV samples eight distinct parents per category with seed 2026. A reviewer should check the exact variant against the brand page or other reliable evidence, record the source URL and mark uncertain cases unknown. Enter yes/no/unknown for variant and unscented, fresh/floral/woody/sweet/unknown for the primary family, and subtle/medium/strong/unknown for strength. Leave family blank for unscented products. Score only after the sheet is complete. Report unknowns and category results separately. The catalog-flags CSV lists issues to triage separately.

## Run locally from the app folder

Use Python 3.10+ with the standard library. Each command writes to a fresh output directory. The original Duet ZIP stays outside the repository.

```powershell
py -3 research\step1_products.py --handoff "$HOME\Downloads\scentbook_full_handoff.zip"
py -3 research\check_catalog.py "$HOME\Downloads\scentbook_full_handoff.zip"
py -3 -m unittest discover -s research
```

The shortlist re-ranks the cleaned Amazon subset. Each category gets 350 popular parents by rating count, plus up to 50 others with at least 25 ratings and 4.4 overall stars. Their averages are shrunk toward the category mean using 50 prior ratings. Of 3,168 parents, 3,046 have input text. Each receives up to 15 sentences sampled across variants, keeping IDs separate. This is a budget for review, not a final product count or permission to merge. Inspect counts.csv before labeling.

A full raw run can yield a different shortlist. It streams files, keeps candidate metadata and reviewer grouping keys in memory, and writes no reviewer IDs. The optional review scan flags possible child disagreements and reports cohort counts. It does not write training records. Local review text may still be sensitive. Keep outputs in ignored data/ and outside public folders.

```powershell
py -3 research\step1_products.py --raw-dir "$HOME\ScentbookRaw" --reviews --out data\raw-scan
```

The original datarepo URLs returned 404. The four alternate UCSD endpoints returned HTTP 200 on inspection. No downloads are needed for the supplied snapshot. For an optional raw run, save all four under their original filenames in the same folder (7.51 GB compressed total).

- [Beauty metadata](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_Beauty_and_Personal_Care.jsonl.gz)
- [Household metadata](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/meta_categories/meta_Health_and_Household.jsonl.gz)
- [Beauty reviews](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/Beauty_and_Personal_Care.jsonl.gz)
- [Household reviews](https://mcauleylab.ucsd.edu/public_datasets/data/amazon_2023/raw/review_categories/Health_and_Household.jsonl.gz)

Add --crosscat only with All_Beauty.jsonl.gz and Home_and_Kitchen.jsonl.gz available too. The supplied Step 1 log took about 16 minutes on its original machine. Allow roughly 1–2 hours for a human review of 64 items. This audit required no paid model calls. Any new labeling run awaits counts review and a provider choice.
