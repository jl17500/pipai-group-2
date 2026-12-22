# Scentbook

**Find a perfume, candle or shampoo that smells like something you already love.** Scentbook uses a short quiz and your scent ratings to suggest products across 13 categories.

[Try Scentbook](https://myscentbook.up.railway.app/) · [Take the quiz](https://myscentbook.up.railway.app/quiz) · [Run locally](#local-development) · [Team guide](docs/README.md)

<p align="center">
  <img src="docs/screens/explore.png" width="24%" alt="Discover page with a search box and category filters">
  <img src="docs/screens/notes.png" width="24%" alt="Ranking lemon and bergamot above cedar and sandalwood in the quiz">
  <img src="docs/screens/matches.png" width="24%" alt="A Fresh and Woody profile with fragrance and deodorant recommendations">
  <img src="docs/screens/prediction.png" width="24%" alt="Scentbook predicted 3.9 stars for OUAI Detox Shampoo and the test user gave it 4">
</p>

**Try it without an account.** Search for `vanilla`, open Cheirosa 62 and tap the price. Compare the two 90 ml offers, then switch to 240 ml. The prices are snapshots from December 2026.

**Try a prediction.** Take the six-step quiz and sign up to see five picks. You can finish early after the three rankings. Tap **+** to log a scent you know. Rate the smell, then compare your rating with the estimate Scentbook made before you saved it. The screens above use a fictional account.

## How recommendations work

Suppose you love the scent of a shampoo but dislike what it does to your hair. A store review could reflect either experience. Scentbook asks about the smell so the same preference can help rank a candle or a perfume.

| Step | What happens | Code |
| --- | --- | --- |
| Start with a quiz | React collects nine ranked choices and optional preferences. The Flask API uses the quiz to score [8,236 products](docs/catalog-sources.md) and select five distinct scent lines. | [Quiz](frontend/src/Quiz.jsx) · [Ranking](model/personalization.py) |
| Save a rating | The API records the forecast and model version in PostgreSQL before applying the rating. Editing the rating leaves the original forecast intact. | [API](backend/library_api.py) · [Schema](db/ratings_schema.sql) |
| Come back later | Up to 40 recent ratings adjust estimates for related products on that account. A retake replaces the picks and keeps ratings and bookmarks. Training the shared model is a separate step. | [Feedback](model/feedback.py) · [Selection rules](docs/recommendation-selection.md) |

Scentbook multiplies predicted stars by 20 and rounds the result. A **90% match** means about **4.5 out of 5 stars**. The initial quiz weights come from simulated ratings. The team fitted the feedback model on 4,842 Amazon reviews. [Model history and limitations](docs/model-plan.md)

## What we tested

Can the fourth recommendation reflect more of a person's favorite notes without changing the first pick? The [ranking rule](model/personalization.py) allows a replacement within 0.20 predicted stars when it fits the person's choices better.

Across **288 synthetic quizzes**, the rule changed 118 lists and kept every first pick. The five slots together covered **269 distinct products**, up from 240 on the current catalog. Mean predicted stars dipped from 4.38 to 4.37. [Reproduce the comparison](tools/evaluation/quiz_fourth_check.py) with the bundled catalog after setup.

The rule increased variety in the simulation. We still need to test whether people prefer those picks. Regular accounts can turn off [prediction comparisons and evaluation exports](docs/pilot.md#compare-predictions-on-regular-accounts) together in Account → Privacy. The [invitation study](docs/pilot.md) requires separate enrollment.

## Local development

Use Python 3.12, Node.js 22.12+ with npm and PostgreSQL. Create two empty local databases named `scentbook` and `scentbook_test`. These PowerShell commands assume your PostgreSQL role can connect locally. Adjust the URLs for your own role if needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
$env:DATABASE_URL = "postgresql://localhost/scentbook"
$env:TEST_DATABASE_URL = "postgresql://localhost/scentbook_test"
Push-Location frontend
npm ci
npm run build
Pop-Location
$env:MIGRATION_DATABASE_URL = $env:DATABASE_URL
.\.venv\Scripts\python.exe -m backend.maintenance migrate
Remove-Item Env:MIGRATION_DATABASE_URL
.\.venv\Scripts\python.exe app.py
```

Open [localhost:5050](http://localhost:5050). Flask serves the React build. Apply migrations before starting the server. For macOS, Linux, Vite development or Railway deployment, see [operations](docs/operations.md).

### Try the V3 ranking locally

Set `$env:SCENTBOOK_RANKING_V3 = "1"` before starting Flask. With the default
matcher, the next quiz or full batch compares each forecast with the average
quiz score of eligible products in its category. The reference excludes
personal feedback so a low rating keeps its effect. Within each 0.03-star
band, explicit preferences and evidence for favorite notes break ties.
A fixed shuffle resolves any remaining ties independent of catalog file order.

This changes the order only. A candle can appear above a higher-scoring perfume.
Saved and displayed predictions keep their original values. New V3 batches
carry `+ranking-v3` in `suggestions.model_version`. Existing lists, individual
swaps, style refills and the other experimental matchers keep their current behavior.
The ranking flag leaves all [seven forecasts](docs/pilot.md#compare-predictions-on-regular-accounts) unchanged.

Clear the setting with `Remove-Item Env:SCENTBOOK_RANKING_V3` and restart
to return to the default order. Run the original replay below with V3 off.

## Verify a change

Stop the server with Ctrl+C. Use the same PowerShell session and a **disposable test database**. The replay writes synthetic profiles and checks recommendation order and scores against saved results for 288 quizzes and 72 follow-up actions.

```powershell
$env:MIGRATION_DATABASE_URL = $env:TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m backend.maintenance migrate
Remove-Item Env:MIGRATION_DATABASE_URL
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m tools.evaluation.check_quiz_parity
.\.venv\Scripts\python.exe -m tools.evaluation.quiz_fourth_check
Push-Location frontend
node --test
Pop-Location
```

[Pull request checks](.github/workflows/checks.yml) · [Browser tests](tests/browser) · [Model comparison settings](docs/pilot.md#compare-predictions-on-regular-accounts) · [Catalog sources](research/INTAKE.md) · [Quiz report](db/reports/quiz_results.sql)

Built by **PiPAI Group 2** in Fall 2026.
