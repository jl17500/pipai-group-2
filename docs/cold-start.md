# What the quiz can tell us before a first rating

**Use the new ordering in a pilot. Keep the existing star model as the baseline.** The existing quiz can distinguish preferences that used to collapse into one family. We have evidence that this affects selection. We still need blind ratings from people who completed the quiz to measure accuracy.

## Production defaults

Both entry points now use `SCENTBOOK_QUIZ_NOTES=bundled`, `SCENTBOOK_LEAD=1` and `SCENTBOOK_FOURTH_PICK=1` when unset. Leave `SCENTBOOK_QUIZ_CANDIDATE` and `SCENTBOOK_PROFILE_MODEL` unset for the standard predictor. Use `app:app` in production. The app still requires its usual PostgreSQL configuration.

The packaged file stores numeric increases to cue strength for 951 perfumes. The remaining products use the same signals as the reference preview without overrides. The file excludes raw note lists, private review samples and account data. It is checked against perfume identities, audience labels, exclusions and quiz cue definitions at startup. An incompatible file stops startup with a rebuild instruction. Adding care products alone does not require rebuilding the perfume weights.

For a reproducible release check, set `TEST_DATABASE_URL` to a fresh disposable PostgreSQL database separate from the application. Run `python -m tools.evaluation.check_quiz_parity` with the default settings. This writes synthetic guest sessions to the test database. The replay loads the original 4,133 products. It compares ordered product IDs, forecasts, wildcard flags and the full estimates from 288 quizzes and 72 follow-up actions against a digest captured on commit `2dfe8f4` with the private perfume file and fourth-pick rule enabled. The extra actions cover pagination, swapping, rating, editing and retaking. Run `python -m unittest tests.test_catalog_additions` for the expanded catalog. An intentional change to the original products or ranking requires review of the reference outputs before updating the digest. This is a reproducibility test. It cannot measure how much people like the results.

To roll back the selection policy, set `SCENTBOOK_QUIZ_NOTES=catalog` and `SCENTBOOK_FOURTH_PICK=0`, then restart. Keep `SCENTBOOK_LEAD=1`. Past matches retain their IDs and recorded policy. The change applies to new selections. Test profiles remain private regardless of ranking settings.

## Historical audit before catalog expansion

The figures below describe the earlier 3,528-product snapshot. See [the updated pilot check](pre-pilot-check.md) for the current selection test.

The audit uses 288 empty profiles with fixed background answers (Prefer not to say, 21–24, Student, Everyday). Each of the 24 rankings occurs 12 times on each grid. Grids are shuffled separately with seed 1729. This is a controlled diagnostic, not a population sample.

| Selection method | Distinct first picks | Distinct products across all five slots | Average estimated stars |
| --- | ---: | ---: | ---: |
| Existing model and selection policy | 8 | 37 | 4.378 |
| Quiz cues with the bundled catalog | 24 | 133 | 4.378 |
| Quiz cues with local perfume layers | 37 | 156 | 4.378 |

Of 288 profiles, 232 had multiple products tied for the highest estimated rating. The last method changed 217 first picks. It left the five star values in their original sequence for all 288 quizzes. Only 271 of 1,440 original product slots were still represented in their respective sets. That much turnover warrants a controlled test. The new most frequent winner, Swiss Arabian Oud Al Ghutra, still led 59 times.

### Why we see high percentages

The app multiplies predicted stars by 20 and rounds. A displayed 90% is approximately 4.5 stars. It is not a measured probability of liking the scent.

| Quiz pattern | All product scores displaying 90% or higher | First five displaying 90% or higher |
| --- | ---: | ---: |
| 288 mixed rankings | 1.66% | 26.94% |
| 24 identical orders across all three grids | 10.92% | 95.83% |

The second row is a stress test. The three sets of quiz choices are aligned in the interface, so repeating the same tap order makes the model infer a very strong family preference. Selecting the top scores further concentrates high estimates. Neither test establishes miscalibration. No score was manually raised or lowered.

**Category gap.** Before the fourth-pick experiment, neither method surfaced a candle in the first five across the 288 cases. The fitted candle coefficient is about −0.327 stars relative to a perfume with the same mix, before clipping. Care products use the midpoint of the two offsets. Compare within-category ranking against global ranking on real users before changing that coefficient. The quiz currently does not ask which categories someone wants.

## Preview experiment • A closer scent fit in fourth place

The first three picks and fifth wildcard stay fixed. In a new batch of five, the fourth card may change when a product from a category outside the first three meets all three conditions.

1. Its unrounded match percentage is at most four points lower (0.20 stars). Keep the product’s actual predicted rating.
2. It matches more first choices across the three grids and has stronger combined evidence for them. Count each grid once and require a cue weight of at least 0.40. This editorial threshold excludes weak associations. Assortments and odor eliminators are screened out of the extra evidence.
3. Its overall quiz affinity, including lower-ranked choices, is positive and higher than the original fourth pick’s affinity.

The most matched first choices win. Ties retain the established order by predicted stars, quiz affinity and existing fallback. All thirteen categories use the same rule. No category is guaranteed a slot. All original lines stay reserved during replacement to avoid duplicates. Swapping a card keeps the existing same-category behavior. Each additional batch of five may refine its own fourth pick without disturbing earlier cards.

| 288 mixed quizzes, with local perfume layers | Before | Preview |
| --- | ---: | ---: |
| Categories represented across all sets | 9 | 10 |
| Profiles with a candle | 0 | 75 |
| Unique products shown | 156 | 186 |
| First choices matched per fourth pick | 0.78 | 1.34 |
| Mean predicted stars across all five slots | 4.3777 | 4.3649 |

Only 141 profiles changed. The separate stress test changed 12 of 24. These counts measure selection behavior and use the same editorial cue definitions as the rule. They cannot establish higher user satisfaction or predictive accuracy.

**Historical example from the classic quiz.** Select Prefer not to say, 21–24, Student, Everyday. Rank Coconut, Fresh flowers, Leather on the first grid. Then choose Spring garden, Bakery, Air after rain. Finally choose Vanilla & tonka bean, Cedar & sandalwood, Rose & peony. The fourth pick changes from Dove Replenish Body Wash (90%, coconut) to K. Hall Designs Milk (87%, coconut and vanilla).

## Where the evidence comes from

- The current catalog has [8,236 entries](catalog-sources.md). Care tags retain their source type from catalog/care_sources.csv. Intensity stays unknown. Texture, sweetness and freshness use existing descriptors when present. Missing descriptors do not mean low intensity or an absence of sweetness.
- Candle titles supply lower-weight clues for 1,016 entries after screening materials, sets and other non-candle products. The title must be consistent with an existing tag. Both can originate from the same listing. These clues are not independent verification.
- The optional [teammate perfume file](https://github.com/pgue25/scent-models/blob/3faa862fbeaa18576347d6f45a83452b52dfe2fe/data/kaggle_products.csv) adds recognized top, middle or base notes to 1,075 perfumes. Matching requires a unique normalized full brand and name including numbers, audience and ordered accord list. An existing incorrect Amazon-to-perfume link can still survive this check. Ten potentially mixed parent ASINs from the earlier review audit are excluded from the note signal. They stay in the baseline catalog.
- With the bundled settings, 6,863 products have at least one quiz association, including accord-only evidence. The original 4,133-product preview had 3,181 products with individual note terms and 3,491 with a quiz association. Remaining products can still receive the original score. Raw source rows and locally generated fingerprints stay under ignored storage. Confirm data rights before redistributing derived data.

## What changes in the app

The 12 existing choices map to explicit notes and weaker associations. For example, coconut maps directly to coconut and weakly to tropical and lactonic accords. The first through fourth ranks carry weights 1, 0.4, −0.15 and −0.35. Fourth is filled automatically. It is a weak relative preference signal. The mapping and weights are editorial assumptions, not trained parameters.

For each choice, only the strongest matching note or accord contributes. The tie-breaker sums the signed contributions and divides by one plus total evidence strength. Unmatched products get a neutral tie score. Predicted stars remain the primary ordering key. The existing fallback, distinct scent lines, category rules and wildcard still apply. Only newly issued quiz batches, including swaps and additional picks, use this flag. Previously issued matches, the rating model, Discover and the quiz UI do not change.

A regression test holds the four family averages fixed while swapping the relative positions of coconut and vanilla. Kuumba Made Creamy Coconut Body Oil and Vanilla Bean Body Oil tie on predicted stars for each profile. Their order flips with the preference. A 0.01-star advantage still wins.

## Reproduce locally

Run from the project root with the app dependencies installed. To rebuild the bundled weights after changing perfume identities, use `python -m tools.catalog.build_perfume_cues ../scent-models/data/kaggle_products.csv` with the source linked above. The generator works even if the previous weights file is missing. The separate offline audit commands below use the original catalog and optional local layers.

```sh
python -m tools.evaluation.cold_start_audit --out data/cold-basic
python -m tools.evaluation.cold_start_audit --perfumes ../scent-models/data/kaggle_products.csv
python -m unittest tests.test_cold_start tests.test_fourth_pick
```

The second command is optional. It writes to data/cold-start by default. Each run produces fingerprints.json, example.json, audit.json and aligned.json. The last two files contain aggregate results. No external calls or database are required.

For research, set `SCENTBOOK_QUIZ_NOTES` to the local fingerprint path to use the full artifact. Set it to an empty string to disable cue ordering and both promotions. Use `SCENTBOOK_LEAD=0` to disable lead changes only. Restart after environment changes. Keep raw data and full fingerprints out of Git. The recorded version for a batch includes a hash of the effective links and the active `+lead-1` and `+favorite-fourth-1` rules when applicable.

## Decision before launch

Collect ratings of familiar products before revealing the predictions, with items chosen independently of which method wins. Compare each person's ordering of tied products under both policies, with ties in their actual ratings reported separately. Also measure error for the original predicted stars against real first ratings by category. A tie-breaker cannot fix numerical calibration. Keep test accounts and later edits out of that evaluation.
