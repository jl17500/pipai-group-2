# Scentbook pilot check · December 16, 2026

**Decision** · Rehearse on a real iPhone and Android, then invite a first group of five. Keep the nine required scent choices, the live model and the experimental predictor fixed for the first cohort. No additional quiz or feedback screens are needed.

## What we verified locally

- The app serves 120 transparent product photos from its own build. If a cutout fails, it tries the brand image. If both fail, the card shows the brand and “No photo”. See [57 photo decisions still open](photo-review.csv). The 77 other care photos were left alone.
- Chromium simulated widths of 320, 390 and 1280 pixels. The checks covered interrupted quizzes, Back, slow loading, missing images, form errors and offline retries. They do not test Safari, a real phone keyboard or a cellular connection.
- A team-only invitation on a disposable database reached five results, recorded visible impressions, saved an initial rating and accepted an edit. After reload the shelf showed the edit. The study retained the first rating and both forecasts. These were scripted actions, excluded from user evaluation.
- The frontend and Python test suites passed. Run the app from the production entry point for the study. The preview can include additional perfume notes and an experimental fourth pick.

## What to measure

1. Count unique invitees, starters, completions, and people with at least one eligible rating. Check that the first few people can complete the quiz and log scents without help. If almost nobody rates, fix that friction before increasing enrollment.
2. Compare the live and experimental forecasts on the same first ratings. Report the number of people, mean absolute star error per person, and how often the model gets the order right for pairs of products the person rated differently. Keep first-use and after-feedback results separate.
3. Only 13 of 254 products outside perfume and candles have a catalog review average. All 13 are laundry products. Report the coverage of any popularity comparison. For the other care products, compare both predictors on the same ratings and report uncertainty. Keep sparse categories exploratory.
4. A displayed 90% represents a predicted 4.5 out of 5. Natural use is self-selected and people may already have seen the score. Treat observed agreement as pilot evidence. It cannot establish an individual probability of liking the scent.

Before sending a link, set a study contact and deletion date, obtain permission, and follow [the invitation instructions](pilot.md). Use one private invitation per participant. The general preview link does not enroll participants.

## First recommendations in the bundled app

Run `python quiz_coverage.py` with default settings and no private notes. The three four-item ranking grids have 24 × 24 × 24 orders. We tested every combination once with optional choices blank and no rating history. This weights combinations equally, which is unlikely to match actual users.

All 13,824 combinations produced five different product IDs, with the detail forecast matching the selected forecast. The model produced 1,374 different ordered lists, 147 different first choices and 295 products overall. Rasasi Rose led 2,619 times (18.9%). No candles appeared in those 69,120 slots.

## Which version to pilot

Run `python quiz_fourth_check.py` with the same defaults. With the current lead rule and bundled catalog, we compared the existing fourth-pick experiment on the same 288 fixed quiz profiles.

| Measure | Standard | Fourth-pick experiment |
| --- | ---: | ---: |
| Distinct products in the first five | 153 | 183 |
| Profiles shown a candle | 0 | 75 |
| Average predicted stars across five slots | 4.3771 | 4.3643 |

The experiment changed 141 lists. All first picks stayed the same. The experiment selects a close alternative with stronger evidence from the person's favorite options, with no increase to any product's forecast. It cannot resolve concentration at the top. Test it in rehearsal for broader coverage. Keep the version fixed and recorded during the study. The standard server currently does not enable the experiment. No new predictor was trained in this pass.
