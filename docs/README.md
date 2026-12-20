# Scentbook team guide

Use the [setup instructions](../README.md#local-development) to run Scentbook locally.
See [operations](operations.md) for deployment, review tools and data exports.
The [live app](https://myscentbook.up.railway.app/) uses regular accounts.
Use a separate database for tests and rehearsals.

## Prepare a demo

Read the [quiz comparison](quiz-options.md) for the nine required choices.
The [recommendation rules](recommendation-selection.md) explain swaps and repeated scents.
Check the [release settings](cold-start.md#production-defaults) before comparing results.

## Welcome early users

Share the [live site](https://myscentbook.up.railway.app/) with people who want to keep using their accounts.
See [regular use and study enrollment](pilot.md) before asking for feedback.

## Run the optional study

Start with the [phone checklist](pre-pilot-check.md).
Follow the [invitation guide](pilot.md) for consent, team rehearsals and withdrawal.
Keep invitation links and exports private.

## Choose the right report

Use the [six-model comparison](pilot.md#compare-predictions-on-regular-accounts) for prediction accuracy. It uses first ratings, groups by model version and breaks out category, earlier rating count and score visibility. The [evaluation CSV](operations.md#cross-category-research) follows the same account preference.

The [quiz query](../db/reports/quiz_results.sql) compares original picks with current linked ratings.
It counts matches returned by the server. A person may have seen fewer cards.

The [pilot report](../tools/reports/pilot_report.py) keeps the first rating per person and product.
If someone changes 2 stars to 4, the pilot uses 2 and the quiz query uses 4
when that rating belongs to an original suggestion.

## Check product data

Use the [catalog intake notes](../research/INTAKE.md) for product sources
and the [photo review file](photo-review.csv) for pictures that need checking.
