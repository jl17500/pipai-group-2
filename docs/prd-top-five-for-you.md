# Top 5 For You

## Problem and user

Someone who has taken the scent quiz wants a short, ranked list of products to explore based on their preferences. The current result shows three picks. This feature gives them five in the same quiz flow.

## Screen and acceptance criteria

- The survey runs one step at a time (about you, then each of the 3 ranking grids) with a progress bar and Back / Next. **Next** is enabled only when the step is fully answered.
- After the last step the survey is replaced by the results: the person's top scent family and exactly five distinct product cards in model rank order, alternating perfumes and candles (see `model/recommender.py`). The fifth is a "Something different" product from another scent family. Each card shows name, category, family, notes and predicted rating out of five.
- The cards are shown highest predicted rating first, with "Something different" last.
- Each card asks **Have you smelled this?** **Yes** shows "How much did you like it?" with 1-5 stars. **No, show another** replaces the card with the next best product of the same category (or another "Something different" one) that hasn't been shown yet.
- **Submit ratings** saves the rated cards (`POST /api/ratings`) and shows a thank-you screen with **Show me 5 more** (five products not shown yet) and **Start over**. With nothing rated, the button is **Show me 5 more**.
- If loading recommendations or saving fails, the page shows an error and lets the user try again.

## Data and dependencies

This version uses the current survey answers, the fitted v2 survey model (trained on synthetic survey takers), and its list of real Amazon perfumes and candles. The ranking uses the predicted ratings already produced by that model. Saved ratings are not used live: the model repo's `export/retrain.py` refits on them by hand and replaces the model only if it does better on the newest held-out people.

## API contract

- **Method and path** `GET /api/recommend`
- **Request** The 16 survey parameters in `model/INTEGRATION.md`, section 3 (4 about-you answers; 12 ranks from `1` to `4`, each rank once per grid). The page also sends `limit=5` and `wildcard=1`, and for "Show me 5 more" `exclude=<comma-separated product ids already shown>`. Optional `category=perfume` or `candle`.
- **Success** HTTP `200` with `data`, `top_family`, and `products`. Each product includes `product_id`, `name`, `category`, `notes`, `family`, `wildcard`, and `predicted_rating`. Omitting `limit` returns the existing three results. An explicit `limit=3` returns the same three results.
- **Validation** HTTP `400` with an `error` message for invalid survey parameters, a `limit` other than `1`, `3` or `5`, an unknown `category`, or a `wildcard` other than `0` or `1`.
- **Saving ratings** `POST /api/ratings` with JSON `{visitor_id, response_id (null the first time), answers (the 16 survey answers), ratings: [{product_id, stars 1-5, smelled, shown_rank, wildcard, predicted_rating}]}`. Returns `{response_id, saved}`; the page sends `response_id` back with later ratings from the same survey. HTTP `400` for a missing visitor id, invalid answers, an unknown product or stars outside 1-5; `500` if the database cannot be reached.
