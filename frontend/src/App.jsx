import { useState } from "react";

// The Find Your Scent survey (model/INTEGRATION.md, section 3).
const ABOUT_YOU = [
  ["gender", "Gender", ["Male", "Female", "Prefer not to say"]],
  ["age_range", "Age range", ["Under 18", "18-20", "21-24", "25-35", "Over 35"]],
  ["employment", "Current employment status", ["Student", "Professional", "Other"]],
  ["wear_frequency", "How often do you wear perfume or cologne?", ["Everyday", "Special occasions", "Never"]],
];

const GRIDS = [
  ["scent", "Which scents do you like most?", [
    ["clean_linen", "Clean linen"], ["fresh_flowers", "Fresh flowers"], ["leather", "Leather"], ["coconut", "Coconut"]]],
  ["aroma", "Which aromas do you like most?", [
    ["air_after_rain", "Air after rain"], ["spring_garden", "Spring garden"],
    ["cabin_wood_fire", "Cabin with wood fire"], ["bakery", "Bakery"]]],
  ["perfume", "Which perfumes or colognes do you like most?", [
    ["bergamot_lemon", "Bergamot, lemon"], ["rose_peony", "Rose, peony, soft florals"],
    ["cedar_sandalwood", "Cedar, sandalwood"], ["vanilla_tonka", "Vanilla, tonka bean"]]],
];

const STEPS = 1 + GRIDS.length; // about you, then one step per grid

function emptyAnswers() {
  return Object.fromEntries(ABOUT_YOU.map(([key]) => [key, ""]));
}

function visitorId() {
  let id = localStorage.getItem("visitor_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("visitor_id", id);
  }
  return id;
}

function Progress({ step }) {
  return (
    <div className="progress" aria-label={`Step ${step} of ${STEPS}`}>
      <div className="progress-bar" style={{ width: `${(step / STEPS) * 100}%` }} />
      <span>Step {step} of {STEPS}</span>
    </div>
  );
}

function AboutYou({ answers, setAnswer }) {
  return (
    <>
      <h2>A bit about you</h2>
      {ABOUT_YOU.map(([key, label, choices]) => (
        <div className="question" key={key}>
          <p>{label}</p>
          <div className="choices">
            {choices.map((choice) => (
              <button type="button" key={choice} className={answers[key] === choice ? "chip selected" : "chip"}
                onClick={() => setAnswer(key, choice)}>
                {choice}
              </button>
            ))}
          </div>
        </div>
      ))}
    </>
  );
}

// Tap options in order of preference; tap a ranked option again to remove it.
function RankGrid({ grid, title, options, answers, setAnswers }) {
  const order = options.map(([option]) => option)
    .filter((option) => answers[`${grid}_${option}`])
    .sort((a, b) => answers[`${grid}_${a}`] - answers[`${grid}_${b}`]);

  function tap(option) {
    const next = order.includes(option) ? order.filter((o) => o !== option) : [...order, option];
    setAnswers((current) => {
      const updated = { ...current };
      options.forEach(([o]) => delete updated[`${grid}_${o}`]);
      next.forEach((o, i) => { updated[`${grid}_${o}`] = i + 1; });
      return updated;
    });
  }

  return (
    <>
      <h2>{title}</h2>
      <p className="hint">Tap them from favorite to least favorite.</p>
      <div className="rank-list">
        {options.map(([option, label]) => {
          const rank = answers[`${grid}_${option}`];
          return (
            <button type="button" key={option} className={rank ? "rank-option ranked" : "rank-option"} onClick={() => tap(option)}>
              <span className="rank-badge">{rank || ""}</span>
              {label}
            </button>
          );
        })}
      </div>
    </>
  );
}

function Stars({ value, onChange }) {
  return (
    <div className="stars" role="radiogroup" aria-label="Your rating">
      {[1, 2, 3, 4, 5].map((n) => (
        <button type="button" key={n} role="radio" aria-checked={value === n} aria-label={`${n} star${n > 1 ? "s" : ""}`}
          className={n <= (value || 0) ? "star on" : "star"} onClick={() => onChange(value === n ? undefined : n)}>
          ★
        </button>
      ))}
    </div>
  );
}

// Ask first whether they've smelled it: Yes -> rate how much they liked it; No -> swap the card.
function ProductCard({ product, rank, rating, setRating, onSwap, swapping }) {
  return (
    <li className="card">
      {product.wildcard && <span className="tag">Something different</span>}
      <div className="card-head">
        <span className="rank">{rank}</span>
        <div>
          <h3>{product.name}</h3>
          <p className="meta">
            {product.category === "candle" ? "Candle" : "Perfume"} · {product.family}
            {product.notes.length > 0 && <> · {product.notes.join(", ")}</>}
          </p>
        </div>
        <span className="predicted" title="How much the model thinks you'll like it">
          {product.predicted_rating.toFixed(1)}★
        </span>
      </div>
      <div className="card-rate">
        {rating.smelled ? (
          <>
            <span className="ask">How much did you like it?</span>
            <Stars value={rating.stars} onChange={(stars) => setRating({ stars })} />
          </>
        ) : (
          <>
            <span className="ask">Have you smelled this?</span>
            <div className="yes-no">
              <button type="button" onClick={() => setRating({ smelled: true })}>Yes</button>
              <button type="button" disabled={swapping} onClick={onSwap}>{swapping ? "Finding another…" : "No, show another"}</button>
            </div>
          </>
        )}
      </div>
    </li>
  );
}

export default function App() {
  const [screen, setScreen] = useState("welcome"); // welcome | survey | results | thanks
  const [step, setStep] = useState(1);
  const [answers, setAnswers] = useState(emptyAnswers);
  const [result, setResult] = useState(null);
  const [shown, setShown] = useState([]); // every product id shown so far, so "5 more" are new
  const [ratings, setRatings] = useState({});
  const [responseId, setResponseId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [swapping, setSwapping] = useState(null); // product id being swapped
  const [error, setError] = useState("");

  const stepDone = step === 1
    ? ABOUT_YOU.every(([key]) => answers[key])
    : GRIDS[step - 2][2].every(([option]) => answers[`${GRIDS[step - 2][0]}_${option}`]);

  function setAnswer(key, value) {
    setAnswers((current) => ({ ...current, [key]: value }));
  }

  async function loadRecommendations(exclude) {
    setBusy(true);
    setError("");
    const query = new URLSearchParams(answers);
    query.set("limit", "5");
    query.set("wildcard", "1");
    if (exclude.length) query.set("exclude", exclude.join(","));
    try {
      const response = await fetch("/api/recommend?" + query);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error);
      setResult(payload);
      setShown([...exclude, ...payload.products.map((p) => p.product_id)]);
      setRatings({});
      setScreen("results");
      window.scrollTo(0, 0);
    } catch (e) {
      setError(e.message || "Could not load recommendations. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  // "No, I haven't smelled it": replace that card with the next best product of the same kind
  // (same category, or another "something different" one) that hasn't been shown yet.
  async function swapProduct(product) {
    setSwapping(product.product_id);
    setError("");
    const query = new URLSearchParams(answers);
    query.set("limit", "1");
    query.set("exclude", shown.join(","));
    if (product.wildcard) query.set("wildcard", "1");
    else query.set("category", product.category);
    try {
      const response = await fetch("/api/recommend?" + query);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error);
      const next = payload.products[0];
      setShown((current) => (next ? [...current, next.product_id] : current));
      setResult((current) => {
        const others = current.products.filter((p) => p.product_id !== product.product_id);
        const products = next ? [...others, next] : others;
        // keep the order: highest predicted rating first, "something different" last
        products.sort((a, b) => (a.wildcard - b.wildcard) || (b.predicted_rating - a.predicted_rating));
        return { ...current, products };
      });
    } catch (e) {
      setError(e.message || "Could not load another product. Please try again.");
    } finally {
      setSwapping(null);
    }
  }

  async function submitRatings() {
    const rated = result.products
      .map((product, i) => ({ product, i, rating: ratings[product.product_id] }))
      .filter(({ rating }) => rating?.smelled && rating?.stars)
      .map(({ product, i, rating }) => ({
        product_id: product.product_id, stars: rating.stars, smelled: true, shown_rank: i + 1,
        wildcard: product.wildcard, predicted_rating: product.predicted_rating,
      }));
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/ratings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ visitor_id: visitorId(), response_id: responseId, answers, ratings: rated }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error);
      setResponseId(payload.response_id);
      setScreen("thanks");
    } catch (e) {
      setError(e.message || "Could not save your ratings. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  function startOver() {
    setAnswers(emptyAnswers());
    setStep(1);
    setResult(null);
    setShown([]);
    setRatings({});
    setResponseId(null);
    setError("");
    setScreen("welcome");
  }

  const ratedCount = result ? result.products.filter((p) => ratings[p.product_id]?.smelled && ratings[p.product_id]?.stars).length : 0;

  return (
    <main>
      <header>
        <h1>Smell Optimizer</h1>
      </header>

      {screen === "welcome" && (
        <section className="panel center">
          <h2>Find your scent</h2>
          <p>Answer four quick questions and we'll pick perfumes and candles you're likely to love.</p>
          <button className="primary" onClick={() => setScreen("survey")}>Start</button>
        </section>
      )}

      {screen === "survey" && (
        <section className="panel">
          <Progress step={step} />
          {step === 1
            ? <AboutYou answers={answers} setAnswer={setAnswer} />
            : <RankGrid grid={GRIDS[step - 2][0]} title={GRIDS[step - 2][1]} options={GRIDS[step - 2][2]}
                answers={answers} setAnswers={setAnswers} />}
          <div className="nav">
            <button className="secondary" onClick={() => (step === 1 ? setScreen("welcome") : setStep(step - 1))}>Back</button>
            {step < STEPS
              ? <button className="primary" disabled={!stepDone} onClick={() => setStep(step + 1)}>Next</button>
              : <button className="primary" disabled={!stepDone || busy} onClick={() => loadRecommendations([])}>
                  {busy ? "Finding matches…" : "See my matches"}
                </button>}
          </div>
        </section>
      )}

      {screen === "results" && result && (
        <section>
          <div className="panel center">
            <p className="eyebrow">Your scent family</p>
            <h2 className="family">You're a {result.top_family} person</h2>
            <p>Here are 5 picks for you, best match first. If you've smelled one, tell us how much you liked it. It helps the model get better.</p>
          </div>
          <ol className="cards">
            {result.products.map((product, i) => (
              <ProductCard key={product.product_id} product={product} rank={i + 1}
                rating={ratings[product.product_id] || {}}
                setRating={(change) => setRatings((current) => ({ ...current, [product.product_id]: { ...current[product.product_id], ...change } }))}
                onSwap={() => swapProduct(product)} swapping={swapping === product.product_id} />
            ))}
          </ol>
          <div className="nav">
            <button className="secondary" onClick={startOver}>Start over</button>
            {ratedCount > 0 ? (
              <button className="primary" disabled={busy} onClick={submitRatings}>
                {busy ? "Saving…" : `Submit ${ratedCount} rating${ratedCount === 1 ? "" : "s"}`}
              </button>
            ) : (
              <button className="primary" disabled={busy} onClick={() => loadRecommendations(shown)}>
                {busy ? "Finding more…" : "Show me 5 more"}
              </button>
            )}
          </div>
        </section>
      )}

      {screen === "thanks" && (
        <section className="panel center">
          <h2>Thanks!</h2>
          <p>Your ratings are saved. They'll be used the next time the model is retrained.</p>
          <div className="nav center">
            <button className="secondary" onClick={startOver}>Start over</button>
            <button className="primary" disabled={busy} onClick={() => loadRecommendations(shown)}>
              {busy ? "Finding more…" : "Show me 5 more"}
            </button>
          </div>
        </section>
      )}

      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}
