# Scentbook quiz model experiment

## Decision

Keep the current model for the demo. The new candidate reduced average star error in controlled simulations. The evidence for picking the better product in real use remains inconclusive. The demo can use the smoother results transition and optional explanation independently of this experiment.

The quiz form and stored answer format stay unchanged. Enabling or disabling the candidate recalculates current scores from saved answers and recent ratings. Previously issued suggestions retain their IDs and order. The prediction recorded before the first rating stays fixed for evaluation. A percentage is a star estimate multiplied by 20. It is not a probability.

## What was fitted

Two small ridge regressions use 3,000 synthetic people with 18 ratings each. The first uses 2,000 profiles to learn a baseline, four-family agreement and a correction for particular quiz choices relative to their family. The correction uses catalog notes, accords and screened title clues. No external files are needed for scoring. The candidate excludes age, occupation and gender from the star prediction. The existing perfume audience filter still applies to selection.

The second regression uses 1,000 different profiles to learn how previous rating errors transfer to new items. It separates general rating style, category and same-category and cross-category note overlap. A single shampoo rating initially moved 3,527 other predictions in a diagnostic. The revised features require two other observations in a category to adjust its baseline and three across at least two categories for general rating style. Shared-note feedback can apply immediately. The product being scored cannot supply its own feedback. Without a quiz the app keeps the existing ratings-only method.

The simulation samples categories uniformly and varies family tastes, note preferences, generosity, noise and category reversals. It tests engineering assumptions. It does not estimate how common these patterns are in the population. The generator and candidate use the same note mapping, so this evaluation cannot independently validate the tags. The seven fitted coefficients are in model/quiz_candidate.json.

## Held-out checks

The simulator reserves 866 scent lines across the ten categories and 200 new profiles per scenario. The four stress cases reuse the same random seed for comparable profiles. Each profile has 12 targets and either zero or six prior ratings. No target appears in its history. The reference is the app's default matcher. Lower mean absolute error in stars is better.

| Scenario | Quiz only, reference → candidate | Six ratings, reference → candidate |
| --- | --- | --- |
| Mixed tastes | 0.803 → 0.700 | 0.793 → 0.595 |
| Noisier quiz answers | 0.824 → 0.731 | 0.814 → 0.632 |
| Frequent reversals across categories | 0.839 → 0.754 | 0.832 → 0.687 |
| No specific-note effect | 0.797 → 0.699 | 0.787 → 0.601 |

Better absolute errors can coexist with worse ordering. In the last scenario, ordering pairs after six ratings fell from 64.7% to 63.6%. In the mixed scenario, it rose from 66.4% to 67.7%.

## Check against external reviews

Amazon reviewers did not take the quiz. This diagnostic isolates only the feedback adjustment on top of a training-only, shrunk product average. An earlier opinion is excluded from its own baseline. Star ratings describe the whole purchase. Reviews were matched by exact parent ASIN using the teammate's existing split. Results apply only to matched records. The review data were inspected during development, so treat the intervals as descriptive. Use a fresh sample for confirmation.

| Category | People with history | Star error, popularity → adjusted | People with unequal pairs | Pair accuracy, popularity → adjusted | 95% paired interval for change |
| --- | ---: | --- | ---: | --- | --- |
| Perfume | 253 | 0.920 → 0.852 | 123 | 51.3% → 52.5% | −4.9 to +7.1 points |
| Candle | 1,208 | 1.190 → 1.172 | 165 | 54.1% → 53.4% | −6.1 to +4.9 points |

Metrics weight each person equally. Ordering compares unequal-star pairs and awards half credit for tied predictions. Intervals use 2,000 paired bootstrap samples over people. Both ranking intervals include zero. See [aggregate output](quiz-candidate-results.json) for the full results. No real quiz accuracy or care-category accuracy follows from these numbers.

## Reproduce and roll back

Install the app dependencies and NumPy 2.3.5 for training. With experiment flags unset, run the following from the project root. Omit the Amazon option to run just the synthetic checks. Use --save only when intentionally replacing the candidate weights.

```sh
python -m tools.evaluation.train_quiz_candidate --amazon /path/to/amazon_clean.csv /path/to/amazon_candles.csv --report data/local-results.json
python -m unittest tests.test_quiz_candidate
```

Create the ignored data directory first if necessary. To score with the candidate on a test server set SCENTBOOK_QUIZ_CANDIDATE=1 before starting the app. Leave SCENTBOOK_PROFILE_MODEL unset. Restart without the candidate flag to return to the default. The fitted file is bundled and NumPy is unnecessary for serving. The candidate uses product IDs in estimates. The frontend reads both those and the existing mix keys. The legacy /api/recommend endpoint remains unchanged.

For the next real evaluation, freeze both predictors, record the forecast before revealing any score, and compare first scent ratings from the same people and products. Keep people separate across tuning and evaluation. Compare with popularity by category, report coverage and rank accuracy with uncertainty, and keep existing quiz answers.
