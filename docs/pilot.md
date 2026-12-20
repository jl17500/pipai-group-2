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

**Test predictions with my ratings** starts on for regular accounts with a completed quiz. Uncheck it before saving a new rating or in **Account → Privacy**. This stops comparisons across devices and erases the extra records while keeping the library and personal predictions. Re-enabling starts with future first ratings. Removing a rating deletes its comparison. Adding it back does not count again.

Only new first ratings enter the report. Its account count includes people with paired forecasts, regardless of whether they used the default or enabled comparisons themselves. The default does not grant permission for training or the separate invitation study.

The server compares the current prediction, the experimental quiz model with feedback and the quiz alone. It uses the same quiz and earlier ratings before applying the new stars. Only the current prediction reaches the app. The comparison keeps the first stars even after edits, both extra forecasts, model versions, earlier rating count and the rating form used. Existing ratings provide context only. The comparison does not train a model or enable pilot tracking.

### Rollout and reporting

Apply [the schema migration and grants](operations.md#production-deployment) **before deploying the web update**. Use the default live model. Leave `SCENTBOOK_QUIZ_CANDIDATE` and `SCENTBOOK_PROFILE_MODEL` unset. The comparison runs during a first save without another worker. If experimental scoring fails, the rating still saves. Check logs for `Skipped model comparison`.

Run the following on a trusted machine with authorized read access via `DATABASE_URL`. Keep the output private, especially for small groups.

    python -m tools.reports.model_comparison

The report groups results by model version and includes only records with three predictions. For each account it averages absolute errors in stars, then averages across accounts. Lower is better. Start with **3+ (primary)** to see whether feedback improves later predictions. A positive quiz-only minus live error favors personalization. A negative experimental minus live error favors the experimental model. Intervals resample accounts and appear at five accounts. Treat small samples as preliminary. Users choose scents and may already have seen scores, including when rating via Log a scent. The report measures agreement with ratings, not which top-five list people prefer.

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
