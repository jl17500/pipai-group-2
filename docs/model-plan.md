# Scentbook model review

This evaluation predates the [catalog expansion](catalog-sources.md) from 67 to 254 care products. It describes the original data. The expansion did not change the training labels.

## Decision

Keep PostgreSQL. Fix the feedback loop and product data first. Test one pooled model with regularized category differences against simpler baselines. The preview is a working experiment. There is no evidence for rolling out ten independent models or claiming an accuracy gain.

The shopper's question is whether they will enjoy the **smell** of a particular product. For example, someone can love the scent of a shampoo while disliking how it leaves their hair. Use their scent rating as the target. A store review, bookmark, visit, purchase or skipped suggestion answers a different question.

## What the repositories contain

The two generated files in [the app at ee14ed0](https://github.com/jl17500/pipai-group-2/tree/ee14ed0dc362846f0cb429c3ce0afa4720d6a256/model) match [pgue25's rating-loop export](https://github.com/pgue25/scent-models/tree/ef4a29445785bba3bc1f21752cdbc6505a864606/export) byte for byte. The [research branch](https://github.com/pgue25/scent-models/blob/3faa862fbeaa18576347d6f45a83452b52dfe2fe/regression/amazon/output_centered.txt) evaluates real perfume reviews. Its within-person results give limited evidence for adding accords. The app's v2 quiz weights came from 1,000 simulated people and 20,000 ratings. Its 3,274 products reduce to 99 perfume and 44 candle family mixtures. The original quiz ranking ignored ratings and omitted the 67 additional products in catalog/care.json.

| Source | Products | Mean tags | Exact-ID training reviews | Median prior reviews per training user |
|---|---:|---:|---:|---:|
| Perfume, Fragrantica accords and Amazon reviews | 1,311 | 4.91 | 1,527 | 5 |
| Candle, Amazon titles and reviews | 1,963 | 1.51 | 3,315 | 2 |
| Shampoo, brand catalog | 10 | 2.90 | 0 | — |
| Seven other care categories, brand catalogs | 57 | — | 0 | — |

Counts refer to [these files](https://github.com/pgue25/scent-models/blob/ef4a29445785bba3bc1f21752cdbc6505a864606/data/README.md) and the app catalog. Live Railway outcomes were not available. Only **five reviewer IDs** occur in both training sets. Shared coefficients can transfer a general relationship. These data cannot reliably tell us whether someone who likes vanilla in perfume also likes vanilla in shampoo.

## What we measured

Using the existing random within-person Amazon split, predict which of two held-out items each returning reviewer rated higher. Average across unequal-star pairs within each reviewer, awarding half credit for predicted ties, then weight reviewers equally. No test stars enter model fitting or product averages. Exact product IDs exclude 604 perfume and 68 candle rows across train and test. There is potential selection bias from matching and filtering the original datasets.

| Model | Perfume, 123 reviewers | Candle, 165 reviewers |
|---|---:|---:|
| Training-only product mean with shrinkage | 51.3% | 54.0% |
| Shared-note rule | 48.9% | 53.1% |
| Pooled ridge | 52.7% | 52.4% |
| Independent ridge per category | 44.1% | 54.3% |

Shared minus popularity, paired 95% bootstrap intervals over people, was +1.4 percentage points [−4.9, +8.1] for perfume and −1.5 [−8.1, +5.0] for candles. Both include zero. The transfer diagnostic reuses slopes from the opposite category with the target category's training averages. It does not simulate a category with no ratings.

Without the quiz, the interface withholds estimates below a note-overlap threshold. Among pairs where both were scored, the app vs popularity got 53.0% vs 50.8% for perfume (116 people) and 52.4% vs 59.9% for candles (92 people). These selected groups differ from the full sample. None of these tests validates quiz accuracy, the cross-category top five or shopping outcomes.

### Does data richness matter?

Keep the same held-out items and reviewers. Limit features to the first tag, the first two prior ratings in file order, or both. Measure the fraction of items with enough matching history for the app to display a ratings-only estimate.

| Inputs | Perfume, 658 items | Candle, 1,538 items |
|---|---:|---:|
| All tags and up to 40 prior ratings | 95.6% | 58.1% |
| First tag only | 46.8% | 37.1% |
| Up to two ratings only | 66.0% | 48.1% |
| Both limits | 17.0% | 27.2% |

This shows how coverage depends on the inputs and the overlap threshold. Extra tags can increase coverage even when inaccurate. Validate notes independently and measure ranking separately.

## How the preview works

1. Project care products into the four quiz families using the editorial family and mapped notes. Average the two existing category offsets for unknown categories. The quiz weights remain synthetic.
2. Fit one ridge regression to deviations from category averages. Inputs are a shrunk item effect, user rating tendency and preference for overlapping notes relative to that tendency. Remove each target from its own training features. Give categories equal total weight and reviewers equal weight within category. Only coefficients, training means and shrunk item effects are bundled.
3. Use up to 40 recent ratings. Squared Dice similarity measures overlap. Across categories multiply it by 0.4 as a conservative assumption. With a quiz, damp the learned adjustment for weak overlap. Without a quiz require at least 0.1 total similarity. These choices are experimental. A 90% match denotes an estimated 4.5/5.
4. Diversify the first four results by category and reserve a different family when possible. Preserve the original ordered recommendations on an edit. Update displayed estimates, subsequent suggestions and routine picks. The original issued score stays in suggestions. The shelf stores the pre-rating estimate separately. Neither record proves someone actually saw the number.
5. Keep first-rating context through edits. The private export includes original survey ranks, avoids demographics and groups retakes by profile. Deleted ratings are excluded. It contains the latest label per product, so it cannot reconstruct historical edits. The upstream retrainer currently drops unknown care IDs and groups by survey response. Adapt that importer before retraining on app feedback.

## Next experiments in order

1. **Verify identities and notes.** Use the care audit CSV. Match formulas and scent variants before attaching Amazon ratings. Review parent listings that mix scents. Separate store, size and price from scent identity. For the 1,184 one-tag candles, prioritize high-traffic items and verify manufacturer notes. Track the source of each tag, strength, rinse-off versus leave-on use and formulation. Keep missing values unknown.
2. **Collect overlapping histories.** Pilot 100 volunteers each rating two products they already know in three categories at home. Balance prompts across categories and families, allow skips and include dislikes. Aim for about 600 scent ratings to check feasibility. Plan sample size for a later comparison from the observed variance. Keep self-selected examples separate from issued suggestions. Record actual views, position and selection probabilities before evaluating an online exploration policy.
3. **Fit partial pooling.** Learn a global preference for notes plus smaller user-by-category and note-by-category deviations. Regularize sparse deviations toward zero. Compare with popularity, the existing quiz and pooled ridge. Reserve users across all retakes for cold start. For returning users hold out later outcomes. For transfer hide an entire category per user. Group formula variants, compute all features from prior data only and reserve a fresh final test after tuning.
4. **Measure shopping quality.** Within the requested category and budget, measure top-five ranking and within-person pair accuracy alongside coverage, error in stars, bias by score band and participant counts. Report per category and average equally. Compare to popularity on exactly the same candidates. Only promote a change with a meaningful gain on fresh data and no material regression for smaller categories. Keep affiliate revenue outside match scoring.

## Reproduce

Use the two CSVs from the pinned rating-loop branch above. Install app requirements and NumPy in an offline research environment. Run the following from the app root with the data paths adjusted.

```sh
python -m tools.evaluation.evaluate_ranking ../scent-models/data/amazon_clean.csv ../scent-models/data/amazon_candles.csv --output candidate.json
```

The output must be a new file. Compare it with model/shared.json before considering a new version. The web server does not require NumPy or the training files. Keep exports and raw reviews private. Check source licenses before redistribution.
