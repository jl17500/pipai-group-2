import { useEffect, useState } from "react";

// The Find Your Scent survey (model/INTEGRATION.md, section 3).
const ABOUT_YOU = [
  ["gender", "Gender", ["Male", "Female", "Prefer not to say"]],
  ["age_range", "Age range", ["Under 18", "18-20", "21-24", "25-35", "Over 35"]],
  ["employment", "Current employment status", ["Student", "Professional", "Other"]],
  ["wear_frequency", "How often do you wear perfume or cologne?", ["Everyday", "Special occasions", "Never"]],
];

const GRIDS = [
  ["scent", "Rank these scents from favorite (1) to least favorite (4)", [
    ["clean_linen", "Clean linen"], ["fresh_flowers", "Fresh flowers"], ["leather", "Leather"], ["coconut", "Coconut"]]],
  ["aroma", "Rank these aromas from favorite (1) to least favorite (4)", [
    ["air_after_rain", "Air after rain"], ["spring_garden", "Spring garden"],
    ["cabin_wood_fire", "Cabin with wood fire"], ["bakery", "Bakery"]]],
  ["perfume", "Rank these perfumes/colognes from favorite (1) to least favorite (4)", [
    ["bergamot_lemon", "Bergamot, lemon"], ["rose_peony", "Rose, peony, soft florals"],
    ["cedar_sandalwood", "Cedar, sandalwood"], ["vanilla_tonka", "Vanilla, tonka bean"]]],
];

const RANKS = [1, 2, 3, 4];

const EMPTY_ANSWERS = Object.fromEntries([
  ...ABOUT_YOU.map(([key]) => [key, ""]),
  ...GRIDS.flatMap(([grid, , options]) => options.map(([option]) => [`${grid}_${option}`, ""])),
]);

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

  function setAnswer(key, value) {
    setAnswers((current) => ({ ...current, [key]: value }));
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

      <h2>Find your scent</h2>
      <form onSubmit={onSubmit}>
        {ABOUT_YOU.map(([key, label, choices]) => (
          <label key={key}>
            {label}
            <select name={key} required value={answers[key]} onChange={(event) => setAnswer(key, event.target.value)}>
              <option value="">-</option>
              {choices.map((choice) => (
                <option key={choice} value={choice}>{choice}</option>
              ))}
            </select>
          </label>
        ))}
        {GRIDS.map(([grid, title, options]) => {
          const used = options.map(([option]) => answers[`${grid}_${option}`]);
          return (
            <fieldset key={grid}>
              <legend>{title}</legend>
              {options.map(([option, label]) => {
                const key = `${grid}_${option}`;
                return (
                  <label key={key}>
                    {label}
                    <select name={key} required value={answers[key]} onChange={(event) => setAnswer(key, event.target.value)}>
                      <option value="">-</option>
                      {RANKS.map((rank) => (
                        <option key={rank} value={rank} disabled={used.includes(String(rank)) && answers[key] !== String(rank)}>
                          {rank}
                        </option>
                      ))}
                    </select>
                  </label>
                );
              })}
            </fieldset>
          );
        })}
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
              <p>Your top scent family: {result.top_family}. The model was trained on {result.data} survey data; the products are real Amazon listings.</p>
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
