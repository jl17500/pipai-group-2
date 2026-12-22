# Early users and the optional study

## Regular use

Share [Scentbook](https://myscentbook.up.railway.app/) with early users.
They can keep their accounts, browse the full catalog and return when they try a new scent.
After the quiz, suggest rating the smell of 5 to 10 familiar products across categories.
People can use Log a scent for products outside their recommendations. Skip unfamiliar products.

Start with five people and check that they can finish signup and log a scent without help.
If that goes well, aim for 30 to 50 people in total. These are suggested targets.
Keep the same account after a release. A retake starts a new set of picks while preserving ratings and bookmarks.
Earlier quizzes may lack a record of the original result. Retaking does not restore that record.

## Compare predictions on regular accounts

On **For you**, the rating reminder counts up to five different products. People can dismiss it and keep rating with **+**. Edits do not increase the count.

**Help improve recommendations** starts on for regular accounts after the quiz. The only switch is in **Account → Privacy**. Turning it off erases the extra comparison records, stops new comparisons across devices and excludes the account from future evaluation exports. Saved ratings, preferences, private recommendations and the separate public sharing choice stay intact. Dispose of older files separately. Re-enabling starts with future first ratings. Removing a rating deletes its comparison. Adding it back does not count again.

Before applying the first stars for each new product, the server records these forecasts for evaluation.

| Forecast | Inputs |
|---|---|
| Live | The current personalized prediction, including feedback learned from Amazon reviews |
| Quiz only | The quiz estimate before personal rating adjustments |
| Experimental | The existing synthetic quiz candidate with earlier ratings |
| No Amazon | The same quiz estimates plus personal rating differences pooled by category and similar notes. This uses the existing profile model without Amazon review averages, item effects, fitted centers or feedback coefficients. |
| Popularity | Published public average stars at rating time, including brand reviews. Review count measures reach. Missing scores stay unknown. |
| Ensemble | Arithmetic mean of the available scores from the five forecasts above. The snapshot records the number used. A missing forecast gets no weight. With no inputs the ensemble is missing. |
| Capped personal | Live plus a correction for how high or low this person’s earlier forecasts ran. The ensemble excludes this score. |

For each earlier eligible product, subtract its frozen live estimate from its first smell rating and limit the difference to ±1 star. Sum those differences, divide by the number of pairs plus three and round to hundredths (ties away from zero). Add the result to live and keep the score between 0.5 and 5. A 1-star rating against a 4-star estimate lowers the next forecast by 0.25 stars if it is the only pair. With no pairs the forecast equals live.

Only active ratings with a saved comparison from the current evaluation period contribute a pair. A quiz retake keeps these pairs. An edit keeps the first label, a removal drops that pair and opting out clears them all. The correction uses every eligible pair, even beyond the live model’s history window. The snapshot stores the score, pair count and version (`capped-personal-1`) in the existing comparison field. No additional migration is needed on an installation already recording six forecasts.

Only the live prediction controls the app. The profile model also changes how ratings are combined, so its difference from live cannot isolate the effect of removing one coefficient. None of the comparisons re-rank the catalog, train a model, or enroll someone in the invitation study.

The snapshot keeps the first stars through edits. The tab checks whether at least half of the personal score or public review label was visible before save. Only visibility flags for the rated product and the rating entry point accompany the rating. No ordinary browsing events are sent to the invitation study. A refresh, another device or a missing signal can hide earlier exposure. A quiz suggestion records an offer, never proof of a view.

### Rollout and reporting

Apply [the schema migration and grants](operations.md#production-deployment) **before deploying the web update**. Use the default live model. Leave `SCENTBOOK_QUIZ_CANDIDATE` and `SCENTBOOK_PROFILE_MODEL` unset. The comparison runs during a first save without another worker. If experimental scoring fails, the rating still saves. Check logs for `Skipped model comparison`.

Run the following on a trusted machine with authorized read access via `DATABASE_URL`. Keep the output private, especially for small groups.

    python -m tools.reports.model_comparison

The report groups snapshots by version. Start with **3+ (primary)**. It compares all seven forecasts on the same first ratings after at least three earlier ratings. Older six-way results stay separate. **Live vs capped · 3+ usable pairs** checks the correction even on products without public reviews. The usable pair count can be smaller than the total history after an opt-out or a guest session. Error is the mean absolute difference in stars per account, averaged equally across accounts. Lower is better. A positive popularity minus live difference favors live. The 95% intervals resample accounts and appear from five accounts. Treat small samples as preliminary.

Check **Likes after a dislike** for overcorrection. It compares live and capped on ratings of 4 or more after an earlier rating of 2 or less. This uses retained first ratings across versions, so removing an earlier dislike can change the group. A low rating alone does not mean the next product will also be a miss.

Check the paired counts, product categories, earlier rating counts, visibility groups, review volume and equal-product result. A large change when products get equal weight suggests the most frequently rated products drove the result. Rows labeled **no public score required** retain products without reviews, with ensemble weights redistributed among the remaining models. Earlier snapshots stay in separate version groups. Never fill those gaps from a later catalog. People choose which products to rate, so this measures prediction error on rated items. It cannot tell us which list people would prefer.

### Test a scent-only feedback step offline

    python -m tools.evaluation.scent_calibration

This read-only replay applies the same capped rule twice. The first starts from each product’s live forecast. The second starts from its quiz forecast and measures earlier errors against those products’ own quiz forecasts. The second uses no public stars, Amazon review coefficients or fitted product effects in the feedback step. Both retain the existing quiz model and catalog. The correction adjusts someone’s overall rating scale. The existing **No Amazon** comparison also accounts for similarity between scents.

The replay stops an account at the first history gap, tied time, missing input, changed quiz or changed prediction policy. It uses the original labels and scores, then compares the same rows with equal weight per account. Check later ratings after a dislike (2 stars or less) and especially subsequent likes (4 or more) for overcorrection. The replay never saves reconstructed predictions. Use new first ratings for confirmation before considering a change to live scoring.

Keep ensemble weights equal. A future learned version needs separate training permission, enough independent accounts, a separate validation set, an untouched test set and its own version identifier.

For a separate offline experiment, `python -m tools.evaluation.train_quiz_candidate --balance-products` requires NumPy. It gives each product equal total weight using frequencies within each simulated training pass. Compare with the unweighted run on the same held-out lines. The simulation lists any categories without products on both sides of the split and omits them from both runs. This mode cannot overwrite the shipped weights. Real-user training needs separate permission. Keep users and future outcomes out of training folds, calculate weights on training rows only and check results by exposure and review volume. Weighting cannot recover preferences for unseen products.

## Separate invitation study

Ordinary signups stay outside the invitation study. The library saves current ratings
and available forecasts made before each first rating. The [quiz report](../db/reports/quiz_results.sql)
covers original suggestions with a saved result and uses the current linked rating.
Obtain permission before using account data for research or training.
Ratings personalize an account automatically. Retraining the shared model requires a separate review and release.

Use a private invitation when you need recorded impressions or study outcomes that survive removal of a library rating. The link opens the normal quiz.
Accounts on an isolated study database stay there. They do not transfer to production.
Each link attaches to one profile. Register with the invited profile or sign into the intended
account on the study site before opening the link.

Use an isolated PostgreSQL database via DATABASE_URL and the normal app entry point. No research steps are added to the quiz. Invitations are private and bind to one profile. Team rehearsals are excluded from participant reports.

Before sharing a link, explain what is collected and get permission. Suggested invitation text

> This optional study records quiz responses, interactions with products and scent ratings under a profile ID. Collection ends 14 days after we create your link. We retain study records after that window for analysis. Your first rating is kept for evaluation even if you edit it. Contact the team with your invitation to withdraw your study records. Your regular library stays intact.

Set a deletion date and contact for participants before distributing invitations. Keep the links and reports private. The commands below use an example host. Replace it with the actual HTTPS origin. Use a fresh file name for each invitation batch.

    python -m tools.reports.pilot_report invite --base https://your.host --count 2 --name rehearsal --team
    python -m tools.reports.pilot_report report --team
    python -m tools.reports.pilot_report invite --base https://your.host --count 50 --name cohort
    python -m tools.reports.pilot_report report
    python -m tools.reports.pilot_report withdraw

Files go to private_exports. Share one link per consenting person. Withdrawal prompts privately for the invitation, deletes that member and associated study data, and leaves regular account data alone. Regenerate reports and dispose of outdated exports separately.

Use the first observed rating for each participant and product. Compare models on the same observations with available predictions. Report the number of participants and ratings alongside errors. People choose which products to rate and may have seen the suggested match. This measures agreement in natural use and cannot establish blind accuracy or the causal effect of showing a recommendation.
