# Top 5 For You

## Problem and user

Someone who has taken the scent quiz wants a short, ranked list of products to explore based on their preferences. The current result shows three picks. This feature gives them five in the same quiz flow.

## Screen and acceptance criteria

- After all nine questions are answered and the user selects **Recommend**, a **Top 5 For You** section appears below the quiz.
- The section shows exactly five distinct products in model rank order, highest predicted rating first. Each result shows its name, category, and predicted rating out of five.
- The section shows the inferred persona and identifies the data as synthetic and the products as fictional.
- Submitting new answers replaces the previous list. If loading recommendations fails, the page shows an error and lets the user try again.

## Data and dependencies

This version uses the current quiz answers, the fitted persona model, and its synthetic product catalog. The ranking uses the predicted ratings already produced by that model. Incorporating separately saved product ratings depends on the team's Rating Feature and a model interface that accepts those ratings.

## API contract

- **Method and path** `GET /api/recommend`
- **Request** The existing nine quiz parameters each take a whole number from `1` to `6`. The quiz page also sends `limit=5`.
- **Success** HTTP `200` with `data`, `persona`, and `products`. Each product includes `product_id`, `name`, `category`, and `predicted_rating`. Omitting `limit` returns the existing three results. An explicit `limit=3` returns the same three results.
- **Validation** HTTP `400` with an `error` message for invalid quiz parameters or a `limit` other than `3` or `5`.
