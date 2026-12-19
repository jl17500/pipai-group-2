# Scentbook pilot check · December 18, 2026

**Decision** · Rehearse on a real iPhone and Android, then invite a first group of five. Keep the nine required scent choices, the live model and the experimental predictor fixed for the first cohort. No additional quiz or feedback screens are needed.

For people who want to keep using Scentbook, see [regular signup](pilot.md#regular-use). The private invitations below apply only to the optional study.

## What we verified locally

- The app serves 120 transparent product photos from its own build. If a cutout fails, it tries the brand image. If both fail, the card shows the brand and “No photo”. See [57 photo decisions still open](photo-review.csv). The [catalog expansion](../research/INTAKE.md) added 605 remotely hosted images.
- Chromium simulated widths of 320, 390 and 1280 pixels. The checks covered interrupted quizzes, Back, slow loading, missing images, form errors and offline retries. They do not test Safari, a real phone keyboard or a cellular connection.
- A team-only invitation on a disposable database reached five results, recorded visible impressions, saved an initial rating and accepted an edit. After reload the shelf showed the edit. The study retained the first rating and both forecasts. These were scripted actions, excluded from user evaluation.
- The frontend and Python test suites passed. Run the app from the production entry point for the study. Both entry points now use the same packaged perfume weights and fourth-pick rule. Only the private preview enables the test profiles.

## What to measure

1. Count unique invitees, starters, completions, and people with at least one eligible rating. Check that the first few people can complete the quiz and log scents without help. If almost nobody rates, fix that friction before increasing enrollment.
2. Compare the live and experimental forecasts on the same first ratings. Report the number of people, mean absolute star error per person, and how often the model gets the order right for pairs of products the person rated differently. Keep first-use and after-feedback results separate.
3. Of 859 products outside perfume and candles, 344 have a catalog review average. These include 331 Amazon parent averages across variants and 13 laundry ratings from Tide. Report the coverage of any popularity comparison. For the other care products, compare both predictors on the same ratings and report uncertainty. Keep sparse categories exploratory.
4. A displayed 90% represents a predicted 4.5 out of 5. Natural use is self-selected and people may already have seen the score. Treat observed agreement as pilot evidence. It cannot establish an individual probability of liking the scent.

Before sending a link, set a study contact and deletion date, obtain permission, and follow [the invitation instructions](pilot.md). Use one private invitation per participant. The general preview link does not enroll participants.

## Release check for 4,133 products

We compared the production API and the new private preview with the December 16 private preview on isolated PostgreSQL databases. Across the same 288 synthetic profiles, the initial five picks matched exactly, including order, predicted stars and wildcard flags. The 72 follow-up actions also matched. Run [the parity check](cold-start.md#production-defaults) to repeat this comparison.

Run `python -m tools.evaluation.quiz_fourth_check` to isolate the fourth-pick rule. This compares the two ranking settings on 288 fixed profiles, holding the enriched cue weights and lead rule constant.

| Measure | Fourth-pick rule off | Current default |
| --- | ---: | ---: |
| Distinct first picks | 63 | 63 |
| Distinct products in the first five | 183 | 212 |
| Profiles shown a candle | 0 | 39 |
| Average predicted stars across five slots | 4.3772 | 4.3682 |

The rule changed 116 lists. All first picks stayed the same. It can select an alternative up to 0.20 stars below the original fourth pick if the scent evidence is stronger. Every product keeps its own forecast. These figures measure variety and consistency. Actual accuracy still requires real first ratings.

To test all 13,824 possible three-grid orderings with optional choices blank, run `python -m tools.evaluation.quiz_coverage`. The earlier exhaustive results used a different catalog and ranking policy.
