import { useEffect, useState } from "react";

const QUESTIONS = [
  ["roses", "Fresh roses"],
  ["evergreen", "Christmas tree (Evergreen)"],
  ["rain", "Air outside after summer rain"],
  ["cinnamon_rolls", "Freshly baked cinnamon rolls"],
  ["vanilla", "Vanilla candle"],
  ["ginger", "Freshly sliced ginger"],
  ["peaches", "Fresh peaches"],
  ["laundry", "Clean laundry"],
  ["orange_peel", "Orange peel"],
];

const RATINGS = [1, 2, 3, 4, 5, 6];

const EMPTY_ANSWERS = Object.fromEntries(QUESTIONS.map(([key]) => [key, ""]));

export default function App() {
  const [sample, setSample] = useState(null);
  const [answers, setAnswers] = useState(EMPTY_ANSWERS);
  const [result, setResult] = useState(null);
  const [rejected, setRejected] = useState(() => new Set());
  const [isRecommending, setIsRecommending] = useState(false);

  useEffect(() => {
    fetch("/api/sample")
      .then((response) => response.json())
      .then(setSample)
      .catch((error) => setSample({ error: String(error) }));
  }, []);

  async function onSubmit(event) {
    event.preventDefault();
    setRejected(new Set());
    const query = new URLSearchParams(answers);
    query.set("limit", "5");
    setIsRecommending(true);
    setResult(null);
    const fallbackError = "Could not load recommendations. Please try again.";

    try {
      const response = await fetch("/api/recommend?" + query);
      const payload = await response.json();
      setResult(response.ok ? payload : { error: payload.error ?? fallbackError });
    } catch {
      setResult({ error: fallbackError });
    } finally {
      setIsRecommending(false);
    }
  }

  function rejectProduct(productId) {
    setRejected((current) => new Set(current).add(productId));
  }

  return (
    <>
      <h1>Smell Optimizer</h1>

      <h2>Sample from the database (scent_ratings)</h2>
      <table>
        {sample === null ? (
          <tbody>
            <tr><td>Loading…</td></tr>
          </tbody>
        ) : !Array.isArray(sample) ? (
          <tbody>
            <tr><td>{sample.error}</td></tr>
          </tbody>
        ) : (
          <>
            <thead>
              <tr>
                <th>Person</th>
                <th>Item</th>
                <th>Rating</th>
              </tr>
            </thead>
            <tbody>
              {sample.map((row, index) => (
                <tr key={index}>
                  <td>{row.person}</td>
                  <td>{row.item_label}</td>
                  <td>{row.rating_label}</td>
                </tr>
              ))}
            </tbody>
          </>
        )}
      </table>

      <h2>Find your scent persona</h2>
      <p>How much do you like each smell? 1 = strongly dislike, 6 = strongly like.</p>
      <form onSubmit={onSubmit}>
        {QUESTIONS.map(([key, label]) => (
          <label key={key}>
            {label}
            <select
              name={key}
              required
              value={answers[key]}
              onChange={(event) =>
                setAnswers((current) => ({ ...current, [key]: event.target.value }))
              }
            >
              <option value="">-</option>
              {RATINGS.map((rating) => (
                <option key={rating} value={rating}>{rating}</option>
              ))}
            </select>
          </label>
        ))}
        <button type="submit" disabled={isRecommending}>
          {isRecommending ? "Finding matches…" : "Recommend"}
        </button>
      </form>
      <div aria-live="polite">
        {result?.error
          ? result.error
          : result && (
            <section aria-labelledby="top-five-heading">
              <h2 id="top-five-heading">Top 5 For You</h2>
              <p>Persona {result.persona}. These recommendations use {result.data} data and fictional products.</p>
              <ol>
                {result.products.map((product) => (
                  <li key={product.product_id}>
                    {product.name} ({product.category}), predicted rating {product.predicted_rating} / 5
                    {rejected.has(product.product_id) ? (
                      <span> Not for you</span>
                    ) : (
                      <button type="button" onClick={() => rejectProduct(product.product_id)}>
                        Not for me
                      </button>
                    )}
                  </li>
                ))}
              </ol>
            </section>
          )}
      </div>
    </>
  );
}
