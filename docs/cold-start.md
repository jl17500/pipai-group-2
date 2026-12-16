# What the quiz can tell us before a first rating

**Use the new ordering in a pilot. Keep the existing star model as the baseline.** The existing quiz can distinguish preferences that used to collapse into one family. We have evidence that this affects selection. We still need blind ratings from people who completed the quiz to measure accuracy.

## What the audit found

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

The most matched first choices win. Ties retain the established order by predicted stars, quiz affinity and existing fallback. All ten categories use the same rule. No category is guaranteed a slot. All original lines stay reserved during replacement to avoid duplicates. Swapping a card keeps the existing same-category behavior. Each additional batch of five may refine its own fourth pick without disturbing earlier cards.

| 288 mixed quizzes, with local perfume layers | Before | Preview |
| --- | ---: | ---: |
| Categories represented across all sets | 9 | 10 |
| Profiles with a candle | 0 | 75 |
| Unique products shown | 156 | 186 |
| First choices matched per fourth pick | 0.78 | 1.34 |
| Mean predicted stars across all five slots | 4.3777 | 4.3649 |

Only 141 profiles changed. The separate stress test changed 12 of 24. These counts measure selection behavior and use the same editorial cue definitions as the rule. They cannot establish higher user satisfaction or predictive accuracy.

**Reproduce the example** in a fresh guest session. Select Prefer not to say, 21–24, Student, Everyday. Rank Coconut, Fresh flowers, Leather on the first grid. Then choose Spring garden, Bakery, Air after rain. Finally choose Vanilla & tonka bean, Cedar & sandalwood, Rose & peony. The fourth pick changes from Dove Replenish Body Wash (90%, coconut) to K. Hall Designs Milk (87%, coconut and vanilla).

## Where the evidence comes from

- The catalog has 3,528 entries. Care tags retain their source type from care_sources.csv. Intensity stays unknown. Texture, sweetness and freshness use existing descriptors when present. Missing descriptors do not mean low intensity or an absence of sweetness.
- Candle titles supply lower-weight clues for 1,016 entries after screening materials, sets and other non-candle products. The title must be consistent with an existing tag. Both can originate from the same listing. These clues are not independent verification.
- The optional [teammate perfume file](https://github.com/pgue25/scent-models/blob/3faa862fbeaa18576347d6f45a83452b52dfe2fe/data/kaggle_products.csv) adds recognized top, middle or base notes to 1,075 perfumes. Matching requires a unique normalized full brand and name including numbers, audience and ordered accord list. An existing incorrect Amazon-to-perfume link can still survive this check. Ten potentially mixed parent ASINs from the earlier review audit are excluded from the note signal. They stay in the baseline catalog.
- With local enrichment, 2,636 products have individual note terms and 2,958 have at least one quiz association, including accord-only evidence. Remaining products can still receive the original score. Raw source rows and locally generated fingerprints stay under ignored storage. Confirm data rights before redistributing derived data.

## What changes in the app

The 12 existing choices map to explicit notes and weaker associations. For example, coconut maps directly to coconut and weakly to tropical and lactonic accords. The first through fourth ranks carry weights 1, 0.4, −0.15 and −0.35. Fourth is filled automatically. It is a weak relative preference signal. The mapping and weights are editorial assumptions, not trained parameters.

For each choice, only the strongest matching note or accord contributes. The tie-breaker sums the signed contributions and divides by one plus total evidence strength. Unmatched products get a neutral tie score. Predicted stars remain the primary ordering key. The existing fallback, distinct scent lines, category rules and wildcard still apply. Only newly issued quiz batches, including swaps and additional picks, use this flag. Previously issued matches, the rating model, Discover and the quiz UI do not change.

A regression test holds the four family averages fixed while swapping the relative positions of coconut and vanilla. Kuumba Made Creamy Coconut Body Oil and Vanilla Bean Body Oil tie on predicted stars for each profile. Their order flips with the preference. A 0.01-star advantage still wins.

## Reproduce locally

Run from the project root with the app dependencies installed. Leave SCENTBOOK_QUIZ_NOTES unset while building artifacts.

```sh
python cold_start_audit.py --out data/cold-basic
python cold_start_audit.py --perfumes ../scent-models/data/kaggle_products.csv
python -m unittest test_cold_start test_fourth_pick
```

The second command is optional. It writes to data/cold-start by default. Each run produces fingerprints.json, example.json, audit.json and aligned.json. The last two files contain aggregate results. No external calls or database are required.

The default value of SCENTBOOK_QUIZ_NOTES is catalog. Set it to data/cold-start/fingerprints.json for the enriched run. Restart the server and submit a new quiz in a fresh guest session. The server checks catalog identity and records the selection version with new suggestions. Set the variable to an empty string and restart to disable both quiz cue ordering and promotions. To keep quiz cues but disable lead changes, set SCENTBOOK_LEAD=0. Keep generated data out of Git.

For the private preview only, use the preview entry point with both environment settings after preparing a local development database. The catalog option works with the packaged source alone.

```sh
SCENTBOOK_QUIZ_NOTES=catalog SCENTBOOK_FOURTH_PICK=1 gunicorn --bind 127.0.0.1:3000 preview:app
```

Remove SCENTBOOK_FOURTH_PICK and restart to restore the previous fourth pick for new batches. The production app entry point ignores this preview setting. New experimental batches have the selection version suffix `+favorite-fourth-1`. No migration is needed. The audit files compare the three policies under `original`, `quiz_notes` and `favorite_fourth`.

## Decision before launch

Collect ratings of familiar products before revealing the predictions, with items chosen independently of which method wins. Compare each person's ordering of tied products under both policies, with ties in their actual ratings reported separately. Also measure error for the original predicted stars against real first ratings by category. A tie-breaker cannot fix numerical calibration. Keep test accounts and later edits out of that evaluation.
