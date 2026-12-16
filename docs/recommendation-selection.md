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
