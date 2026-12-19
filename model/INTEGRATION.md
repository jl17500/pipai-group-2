# Integrating the Smell Optimizer v2 model into the app

For an agent working inside the app repo (`pipai-group-2`) that has not seen the model repo
(`pgue25/scent-models`). Fitting and evaluation stay in `scent-models` (`data/build_synthetic.py`,
`regression/synthetic/run.py`, `export/export_model.py`); the app gets only the fitted model and
the decision rule. v2 **replaces** v1: the 9-smell 1-6 quiz is retired.

## 1. What these two files do

`survey_model.py` is the fitted model: a ridge regression that takes a person's answers to the
"Find Your Scent" form (gender, age range, employment, how often they wear scent, and three grids
that each rank one fresh, floral, woody and sweet option 1-4) plus a product's scent-family mix,
and predicts the stars (1-5) that person would give the product. `recommender.py` is the decision
rule: it scores every product in its list of 3,274 real Amazon perfumes and candles, ranks each
category by how far a product sits above that category's typical prediction, alternates perfumes
and candles, skips men's perfumes for women and women's perfumes for men, and returns the top N.
Both files are plain numbers and arithmetic with no package imports; `export_model.py` wrote them
and checked that `survey_model.py` reproduces the fitted model on all 20,000 training rows.

The model was fitted on SYNTHETIC survey takers (fake people; see `scent-models/data/README.md`).
The products are real Amazon listings. Say "synthetic" wherever the output is shown.

## 2. Files to copy

| from `scent-models/export/` | to the app |
|---|---|
| `survey_model.py` | `model/survey_model.py` |
| `recommender.py` | `model/recommender.py` |
| `INTEGRATION.md` | `model/INTEGRATION.md` |

Delete v1's `model/persona_model.py`. Keep `model/__init__.py` (empty) so
`from model.recommender import recommend` works from `app.py`. `recommender.py` imports
`survey_model` relatively, so it works inside the `model/` package and when run from its own
folder. Do not edit the two model files to fit the app; the app adapts to them. To change the
model, re-run `python export/export_model.py` in `scent-models` and copy the files again.

## 3. The two functions

The answers dict is the same for both. Keys and allowed values:

| key | values |
|---|---|
| `gender` | `Female`, `Male`, `Prefer not to say` |
| `age_range` | `Under 18`, `18-20`, `21-24`, `25-35`, `Over 35` |
| `employment` | `Student`, `Professional`, `Other` |
| `wear_frequency` | `Everyday`, `Special occasions`, `Never` |
| `scent_clean_linen`, `scent_fresh_flowers`, `scent_leather`, `scent_coconut` | ranks 1-4, each once (1 = favourite) |
| `aroma_air_after_rain`, `aroma_spring_garden`, `aroma_cabin_wood_fire`, `aroma_bakery` | ranks 1-4, each once |
| `perfume_bergamot_lemon`, `perfume_rose_peony`, `perfume_cedar_sandalwood`, `perfume_vanilla_tonka` | ranks 1-4, each once |

Ranks are Python `int`s. A missing answer, an unknown value, or a grid that does not use 1, 2, 3
and 4 once each raises `ValueError` (`survey_model.check_answers`).

**`survey_model.predict_rating(person_features(answers), category, shares)`** (the fitted model)
- Input: `person_features(answers)`; `category` `"perfume"` or `"candle"`; `shares`, the product's
  share of accords in each family, e.g. `{"fresh": 0.8, "floral": 0.2, "woody": 0, "sweet": 0}`.
- Output: predicted stars (a float, not clipped). The app normally does not call this directly.

```python
>>> p = person_features(example)   # example: below
>>> round(predict_rating(p, "perfume", {"fresh": 1, "floral": 0, "woody": 0, "sweet": 0}), 2)
4.84
```

**`recommender.recommend(answers, top_n=3, category=None, exclude=(), wildcard=False)`** (the decision rule)
- Input: the answers dict; how many products; `category` `None` (both, alternating),
  `"perfume"` or `"candle"`; `exclude`, product ids not to show again (e.g. ones already shown);
  `wildcard=True` fills the last slot with the best product from a family other than the
  person's top family ("something different"); with `top_n=1` it returns just one such product
  (used to replace a "something different" card).
- Output: `{"top_family": str, "products": [{"product_id", "name", "category", "notes", "family",
  "wildcard", "predicted_rating"}]}`, highest predicted rating first, the wildcard last
  (the picks still alternate perfume and candle when choosing them). `top_family` is the family the person ranked
  highest on average (fresh, floral, woody or sweet). `product_id` is the Amazon ASIN. `notes` is up
  to 4 of the product's accords/tags; `family` its main family; `wildcard` is true only for the
  "something different" slot. `predicted_rating` is 1-5 stars, 2 decimals.

`survey_model.VERSION` names the model (`"v2"`; `export/retrain.py` writes `"v2-retrained-<date>"`).
The app stores it with every saved rating, so retraining knows which model each person saw.

```python
>>> example = {"gender": "Female", "age_range": "18-20", "employment": "Student",
...     "wear_frequency": "Everyday",
...     "scent_clean_linen": 1, "scent_fresh_flowers": 2, "scent_leather": 4, "scent_coconut": 3,
...     "aroma_air_after_rain": 1, "aroma_spring_garden": 2, "aroma_cabin_wood_fire": 4, "aroma_bakery": 3,
...     "perfume_bergamot_lemon": 1, "perfume_rose_peony": 3, "perfume_cedar_sandalwood": 4,
...     "perfume_vanilla_tonka": 2}
>>> recommend(example, top_n=3)
{"top_family": "fresh", "products": [
  {"product_id": "B0079NVH7G", "name": "3 Wick Tin Candle - Goji Tarocco Orange by Voluspa for Unisex - 12 oz Candle", "category": "candle", "notes": [...], "family": "fresh", "wildcard": false, "predicted_rating": 4.51},
  {"product_id": "B001D0KVIW", "name": "Bath Body Works Pink Grapefruit", "category": "perfume", ..., "predicted_rating": 4.84},
  {"product_id": "B014RR1DKM", "name": "Hosley's Set of 50, Highly Scented Citronella, Sage, Lemongrass & Rosemary Mint", "category": "candle", ..., "predicted_rating": 4.51}]}
```

## 4. Where the data comes from

The model was built from CSV files in `scent-models/data/`: `synthetic_amazon_max_survey.csv`
(one row per fake person, the columns in the table in section 3) and
`synthetic_amazon_max_ratings.csv` (their 1-5 star ratings, the answer key used only for fitting).
The product list inside `recommender.py` comes from real Amazon reviews (`amazon_clean.csv`,
`amazon_candles.csv`).

The app's database (`db/legacy/schema.sql`, loaded by `db/legacy/load_schema.py`) has one table, `scent_ratings`:
one row per (person, category, item_number) with a 1-4 rating (Hate..Love) of an unnamed item
("Perfume 1"). **None of the model's inputs are in the database:**

| model input | table.column | note |
|---|---|---|
| survey answers (4 about-you, 12 ranks) | none | no table stores survey answers; the user enters them on the page and they arrive with the request |
| person | `scent_ratings.person` | not used: the model scores a new person from answers alone |
| product ratings | `scent_ratings.rating` | not usable: 1-4 scale, not 1-5; items are anonymous ("Perfume 1"), not Amazon products; categories include deodorant, body wash, lotion and shampoo, which the model does not cover |
| products | none | the product list is inside `recommender.py` |

So `/api/recommend` reads nothing from the database and writes nothing to it.

**Ratings for retraining.** The app saves what people tell it in two tables of its own
(`db/ratings_schema.sql`, created by the app on first save): `survey_responses` (one row per survey
taken: an anonymous visitor id, the 16 answers, when) and `product_ratings` (one row per product
rated: response id, product id, 1-5 stars, "I've smelled this", position shown, wildcard, the
predicted rating, `survey_model.VERSION`). `data/build_app_ratings.py` pulls them into
`data/app_*.csv` (git-ignored) and `export/retrain.py` refits on them by hand and writes new
model files only if the new model beats both the current model and the best-rated product on the
newest held-out people. Copy the files into `model/` to put it live.

## 5. Backend

Replace v1's `GET /api/recommend`. Query parameters are the 16 answer keys of section 3, all
required, with the values shown there (URL-encoded, e.g. `Prefer+not+to+say`), plus optional
`limit` (`1`, `3` or `5`, default `3`; `1` is for swapping one card, as in `docs/prd-top-five-for-you.md`), optional `category`
(`perfume` or `candle`; leave out for both), optional `exclude` (comma-separated product ids,
for "show me 5 more") and optional `wildcard` (`1` puts a "something different" product last). The route converts the 12 ranks to `int`, calls
`recommend`, and returns JSON. A missing or unknown key, a value not in the table, a grid that
does not use 1-4 once each, or a bad `limit` / `category` returns 400 with an `error` message
(catch `ValueError` from `recommend` for the answer checks).

## 6. Frontend

The page is a step-by-step flow: a welcome screen, then the survey one step at a time (about
you, then each grid; tap the options from favourite to least favourite), then results that
replace the survey: the top family and 5 product cards (`limit=5&wildcard=1`). Each card asks
"Have you smelled this?": Yes shows 1-5 stars ("How much did you like it?"); No swaps the card for
the next best unseen product of the same category, or another "something different" one
(`limit=1&category=...` or `limit=1&wildcard=1`, with `exclude` = everything shown). Submitting sends the ratings to `POST /api/ratings`; after
that the person can ask for 5 more (`exclude` = everything shown) or start over. Response shape:

```json
{
  "data": "synthetic",
  "top_family": "fresh",
  "products": [
    {"product_id": "B001D0KVIW", "name": "Bath Body Works Pink Grapefruit", "category": "perfume",
     "notes": ["citrus"], "family": "fresh", "wildcard": false, "predicted_rating": 4.84}
  ]
}
```

`data` stays `"synthetic"` until the model is refitted on real survey responses.
`top_family` replaces v1's `persona` (a number 0-2), so the page shows "Your top scent family:
fresh" instead of "Persona 0". The products are real, so drop v1's "fictional products" wording.

## 7. Packaging

The app deploys on Railway from its `Dockerfile`, which copies the whole repo (`COPY . .`) and
starts gunicorn on `0.0.0.0` and Railway's `PORT`. A committed `model/` folder is deployed with
the app. Check that `model/` is not in `.gitignore` or `.dockerignore` (it is not), that
`model/__init__.py` exists, and that `requirements.txt` gains nothing: the two files need no
packages. `recommender.py` is about 320 KB because the product list is written into it; that is
expected. `DATABASE_URL` is needed in Railway's Variables for saving ratings, not for recommendations.

## 8. Test

Run the app (`python app.py`, port 8000 unless `PORT` is set). `/api/recommend` needs no
database. In a second terminal, with the example user:

```
curl "http://localhost:8000/api/recommend?gender=Female&age_range=18-20&employment=Student&wear_frequency=Everyday&scent_clean_linen=1&scent_fresh_flowers=2&scent_leather=4&scent_coconut=3&aroma_air_after_rain=1&aroma_spring_garden=2&aroma_cabin_wood_fire=4&aroma_bakery=3&perfume_bergamot_lemon=1&perfume_rose_peony=3&perfume_cedar_sandalwood=4&perfume_vanilla_tonka=2"
```

Expect `top_family` `fresh` and, first, the Voluspa Goji Tarocco Orange candle (4.51), then Bath
Body Works Pink Grapefruit (perfume, 4.84), then the Hosley citronella candle (4.51): the same as
`scent-models/export/output.txt`. A man who ranks the sweet option first and the fresh option last
in every grid gets `top_family` `sweet` and Tom Ford Lost Cherry first. Giving two options in one
grid the same rank, or leaving out a question, returns 400.
