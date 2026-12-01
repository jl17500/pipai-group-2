# Integrating the Smell Optimizer v1 model into the app

For an agent working inside the app repo (`pipai-group-2`) that has not seen the model repo
(`smell-model`). Fitting and evaluation stay in `smell-model` (`model_v1.py`,
`export_model.py`); the app gets only the fitted model and the decision rule.

## 1. What these two files do

`persona_model.py` is the fitted model: it turns a person's 1-6 answers to 9 everyday-smell
questions into a taste profile over 10 scent nodes and returns the nearest of 3 saved k-means
centroids (their persona). `recommender.py` is the decision rule from the 11/24 slides: show the
3 survey products with the highest predicted rating for that persona, where a predicted rating
is the product's community average plus the persona's saved deviation from it. Both files are
plain numbers and arithmetic with no package imports; `export_model.py` wrote them from the
same fit as `model_v1.py` and checked them (120/120 respondents and the slides' new user match).

The model was fitted on SYNTHETIC survey data and the 16 products it ranks are fictional
("Fresh Aquatic No. 1"). Say so wherever its output is shown.

## 2. Files to copy

| from `smell-model/export/` | to the app |
|---|---|
| `persona_model.py` | `model/persona_model.py` |
| `recommender.py` | `model/recommender.py` |
| `INTEGRATION.md` | `model/INTEGRATION.md` |

Add an empty `model/__init__.py` so `from model.recommender import recommend` works from
`app.py`. `recommender.py` imports `persona_model` relatively, so it works inside the `model/`
package and when run from its own folder. Do not edit the two model files to fit the app; the
app adapts to them. To change the model, re-run `python export_model.py` in `smell-model` and
copy the files again.

## 3. The two functions

**`persona_model.predict_persona(answers)`** (the fitted model)
- Input: a dict, question text exactly as in `persona_model.QUESTIONS` -> answer 1-6
  (1 strongly dislike, 6 strongly like). All 9 questions are required; a missing one raises
  `ValueError`.
- Output: persona number 0, 1 or 2.

```python
>>> predict_persona({"Fresh roses": 2, "Christmas tree (Evergreen)": 5,
...     "Air outside after summer rain": 6, "Freshly baked cinnamon rolls": 3,
...     "Vanilla candle": 2, "Freshly sliced ginger": 4, "Fresh peaches": 3,
...     "Clean laundry": 6, "Orange peel": 5})
0
```

**`recommender.recommend(answers, top_n=3)`** (the decision rule)
- Input: the same answers dict; how many products to show (at most 16).
- Output: `{"persona": int, "products": [{"product_id", "name", "category", "predicted_rating"}]}`,
  best first; `predicted_rating` is on the survey's 1-5 product scale.

```python
>>> recommend(same_answers)
{"persona": 0, "products": [
  {"product_id": "P04", "name": "Fresh Aquatic No. 1", "category": "cologne", "predicted_rating": 3.84},
  {"product_id": "P19", "name": "Green Fougere No. 1", "category": "cologne", "predicted_rating": 3.5},
  {"product_id": "P29", "name": "Clean Linen No. 1", "category": "candle", "predicted_rating": 3.36}]}
```

The 3 personas (training people 33 / 32 / 19; persona numbers are arbitrary):

| persona | reads as | top 3 products |
|---|---|---|
| 0 | avoids sweet and spicy | Fresh Aquatic No. 1; Green Fougere No. 1; Clean Linen No. 1 |
| 1 | likes most smells, most of all spicy and citrus | Fresh Aquatic No. 1; Rain & Moss No. 1; Citrus Grove No. 1 |
| 2 | sweet and spicy lover | Sweet Vanilla No. 1; Spiced Chai No. 1; Bakery No. 1 |

## 4. Where the data comes from

The model was built from a Google Forms CSV export (`data/synthetic/form_responses.csv`): one
row per respondent, one column per everyday-smell question (1-6), plus a product-rating grid
that was used only to fit and evaluate the model.

The app's database (`schema.sql`, loaded by `load_schema.py`) has one table, `scent_ratings`:
one row per (person, category, item_number) with a 1-4 rating (Hate..Love) of an unnamed item
("Perfume 1"). **None of the model's inputs are in the database:**

| model input | table.column | note |
|---|---|---|
| 9 everyday-smell answers, 1-6 | none | no table stores quiz answers; the user enters them on the page and they arrive with the request |
| person id | `scent_ratings.person` | not used: the model scores a new person from answers alone |
| product ratings | `scent_ratings.rating` | not usable: 1-4 scale, not 1-5; items are anonymous and are not the model's 16 products; ratings were only the answer key, never an input |

So `/api/recommend` reads nothing from the database and writes nothing to it.

## 5. Backend

Add `GET /api/recommend` to the Flask app. Query parameters are short keys for the 9
questions, each a whole number 1-6, all required:

| key | question |
|---|---|
| `roses` | Fresh roses |
| `evergreen` | Christmas tree (Evergreen) |
| `rain` | Air outside after summer rain |
| `cinnamon_rolls` | Freshly baked cinnamon rolls |
| `vanilla` | Vanilla candle |
| `ginger` | Freshly sliced ginger |
| `peaches` | Fresh peaches |
| `laundry` | Clean laundry |
| `orange_peel` | Orange peel |

It maps the keys to question text, calls `recommend`, and returns JSON. A missing key, an
unknown key or a value outside 1-6 returns 400 with an `error` message.

## 6. Frontend

The one page (`static/index.html`) gets a form with the 9 questions as 1-6 choices and a button.
JavaScript sends the form as the query string to `/api/recommend` and shows the persona and the
3 products. Nothing else changes on the page. Response shape:

```json
{
  "data": "synthetic",
  "persona": 0,
  "products": [
    {"product_id": "P04", "name": "Fresh Aquatic No. 1", "category": "cologne", "predicted_rating": 3.84}
  ]
}
```

`data` stays `"synthetic"` until the model is refitted on real responses and products.

## 7. Packaging

The app deploys on Railway from its `Dockerfile` (App deploy walkthrough, Stage 2), which copies
the whole repo (`COPY . .`) and starts gunicorn on `0.0.0.0` and Railway's `PORT`. So a committed
`model/` folder is deployed with the app. Check that `model/` is not in `.gitignore` or
`.dockerignore` (it is not), that `model/__init__.py` exists, and that `requirements.txt` gains
nothing for the model: the two files need no packages (no scikit-learn, pandas or numpy).
`DATABASE_URL` is still needed in Railway's Variables for `/api/sample`, not for the model.

## 8. Test

Run the app (`python app.py`, port 8000 unless `PORT` is set). `/api/recommend` needs no
database. In a second terminal, with the slides' new user:

```
curl "http://localhost:8000/api/recommend?roses=2&evergreen=5&rain=6&cinnamon_rolls=3&vanilla=2&ginger=4&peaches=3&laundry=6&orange_peel=5"
```

Expect persona 0 and Fresh Aquatic No. 1 (3.84), Green Fougere No. 1 (3.5), Clean Linen No. 1
(3.36), the same as section 6 of `model_v1.py`'s output. A sweet tooth
(`vanilla=6&cinnamon_rolls=6` and 1 for everything else) gets persona 2 with Sweet Vanilla No. 1
first. Leaving out a question returns 400.
