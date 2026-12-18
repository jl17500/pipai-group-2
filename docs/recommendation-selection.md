# How Scentbook chooses distinct recommendations

A discovery slot represents one branded scent. A product still has its own ID, prediction, rating, price and listing. The quiz and both scoring models are unchanged.

The optional `scentGroup` field in `care.json` links named lines across formats. For example, Native Citrus & Herbal Musk shampoo and conditioner share one group. The first pass links 107 entries across 44 groups. These are editorial labels for variety, not evidence that two formulations smell identical. When adding products, check brand, line name and notes. Leave the field out for uncertain pairs. Never merge by a shared note alone.

For new quiz batches, the highest ranked eligible format wins a slot. The first four picks still favor distinct categories and the fifth still explores another family when available. A rating, swap or earlier pick makes the line ineligible for the next batch. This applies to high ratings too. A quiz retake resets the shown and swapped history, but keeps ratings. Discover still lists each format. Previously issued cards stay in place. New batches carry the suffix `+distinct-lines-1` to distinguish their selection policy in reports.

On product pages, both recommendation lists skip rated and swapped lines. Cheaper suggestions still require the same category and labeled size, at least two common notes and a saving of at least 10%. Other recommendations must share notes or family. Personal scores break ties in similarity. The two lists cannot offer the same line.

## Selection check

Run `python -m unittest test_recommendations` with the app dependencies installed. The test uses the 24 rankings of four families, repeats each ranking across the three quiz grids, and varies the three gender responses. Other fields stay at their first option. All 72 scenarios start with empty shelves. They are regression cases, not participants.

| Measure | Prior selector (f5d0fae) | Distinct lines |
| --- | ---: | ---: |
| Profiles with a repeated line in picks 1–5 | 54 | 0 |
| Profiles with a repeated line in picks 1–15 | 54 | 0 |
| Profiles receiving three full batches | 72 | 72 |
| Mean estimated stars across the first five | 4.72 | 4.72 |

Both columns use the same 44 groups to count repeats. To reproduce the baseline, use the prior selector with the annotated care catalog and count unique group keys (falling back to product ID) over the same batches. The reported score is the model's estimate. To measure predictive accuracy, compare pre-rating predictions against later scent ratings from real people.

## Live demo check

Choose Prefer not to say, 21–24, Student and Everyday and rank fresh, floral, woody, sweet in that order on every grid. With the default matcher and no prior ratings, ATTITUDE Herbal Musk Shampoo Bar starts at 4.67 stars (93%). Give Native Citrus & Herbal Musk shampoo one star, then check the ATTITUDE product again. Its estimate is 4.14 (83%). Edit the Native rating to five stars and the ATTITUDE estimate becomes 4.84 (97%). This tests whether feedback affects an unrated product. It cannot tell us which rating the person will give it.

## First pick and shopping coverage, December 15

For a new five-product set, the selector can replace the lead with another product in the same category. It keeps the other four slots, excludes their branded lines and respects prior exclusions. The replacement must score within 0.10 predicted stars of the original lead and at least as high as the second pick. A lower estimate requires stronger first-choice evidence and positive overall quiz fit. Ranking uses the unmodified star estimate plus weighted quiz fit (0.09), first-choice strength (0.027) and a capped review-count term (at most 0.018). Prices and availability do not enter ranking. Individual star estimates are unchanged. New sets using this policy record `+lead-1`. Existing users can keep their answers.

Run `python audit_demo.py` from the project root. This compares ordering with and without the new lead rule, with the preview fourth-pick rule active in both. Use the default scoring model. The first two columns below use the same 288 synthetic quizzes with the same local perfume notes. The last column uses only the bundled catalog. The packaging instructions for local notes are in [cold-start.md](cold-start.md).

| Measure | Earlier preview | Current preview | Catalog only, same preview policy |
| --- | ---: | ---: | ---: |
| Distinct first picks | 37 | 63 | 46 |
| Mean first-pick estimate, stars | 4.5033 | 4.5009 | 4.5003 |
| First pick has a price | 3 | 75 | 88 |
| At least one of five has a price | 276 | 283 | 281 |
| At least one of five has two stores for the same size | 25 | 89 | 83 |

The earlier preview used 299 offers across 209 products. The new snapshot has 375 offers across 259 products, with 17 products comparable at two or more stores for the same size. Keeping the earlier order and applying only the new offers brings the comparison count to 64 of 288. The audit reports that intermediate result as `original_order` when using the local perfume notes. This separates the effect of adding offers from changing order. The simulation measures coverage and variety. Real-world predictive accuracy still requires prospective ratings.

For the private preview, place the optional local fingerprints file at `data/cold-start/fingerprints.json` and set `SCENTBOOK_QUIZ_NOTES=data/cold-start/fingerprints.json` and `SCENTBOOK_FOURTH_PICK=1` before starting `preview:app`. Keep the file out of Git. The production entry point disables the preview-only fourth slot experiment and test profiles.
