# Top 5 For You

## Problem and user

Someone who has taken the scent quiz wants a short, ranked list of products to explore based on their preferences. The current result shows three picks. This feature gives them five in the same quiz flow.

## Screen and acceptance criteria

- After every survey question is answered (4 about-you questions and the 3 ranking grids) and the user selects **Recommend**, a **Top 5 For You** section appears below the quiz.
- The section shows exactly five distinct products in model rank order, alternating perfumes and candles (see `model/recommender.py`). Each result shows its name, category, and predicted rating out of five.
- The section shows the person's top scent family and says the model was trained on synthetic survey data; the products are real Amazon listings.
- Submitting new answers replaces the previous list. If loading recommendations fails, the page shows an error and lets the user try again.

## Data and dependencies

This version uses the current survey answers, the fitted v2 survey model (trained on synthetic survey takers), and its list of real Amazon perfumes and candles. The ranking uses the predicted ratings already produced by that model. Incorporating separately saved product ratings depends on the team's Rating Feature and a model interface that accepts those ratings.

## API contract

- **Method and path** `GET /api/recommend`
- **Request** The 16 survey parameters in `model/INTEGRATION.md`, section 3 (4 about-you answers; 12 ranks from `1` to `4`, each rank once per grid). The page also sends `limit=5`. Optional `category=perfume` or `candle`.
- **Success** HTTP `200` with `data`, `top_family`, and `products`. Each product includes `product_id`, `name`, `category`, and `predicted_rating`. Omitting `limit` returns the existing three results. An explicit `limit=3` returns the same three results.
- **Validation** HTTP `400` with an `error` message for invalid survey parameters, a `limit` other than `3` or `5`, or an unknown `category`.
