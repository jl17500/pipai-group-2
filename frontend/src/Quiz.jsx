import { useState } from "react";
import { Tile } from "./Art";
import { ArrowRight, ArrowLeft } from "lucide-react";

// The Find Your Scent survey (model/INTEGRATION.md, section 3).
const ABOUT_YOU = [
  ["gender", "Gender", ["Male", "Female", "Prefer not to say"]],
  ["age_range", "Age range", ["Under 18", "18-20", "21-24", "25-35", "Over 35"]],
  ["employment", "Occupation", ["Student", "Professional", "Other"]],
  ["wear_frequency", "How often do you wear fragrance?", ["Everyday", "Special occasions", "Never"]],
];

const GRIDS = [
  [
    "scent",
    "Which scents do you like most?",
    [
      ["clean_linen", "Clean linen"],
      ["fresh_flowers", "Fresh flowers"],
      ["leather", "Leather"],
      ["coconut", "Coconut"],
    ],
  ],
  [
    "aroma",
    "Which aromas do you like most?",
    [
      ["air_after_rain", "Air after rain"],
      ["spring_garden", "Spring garden"],
      ["cabin_wood_fire", "Cabin with wood fire"],
      ["bakery", "Bakery"],
    ],
  ],
  [
    "perfume",
    "Which notes do you like most?",
    [
      ["bergamot_lemon", "Bergamot, lemon"],
      ["rose_peony", "Rose, peony, soft florals"],
      ["cedar_sandalwood", "Cedar, sandalwood"],
      ["vanilla_tonka", "Vanilla, tonka bean"],
    ],
  ],
];

const STEPS = 1 + GRIDS.length; // about you, then one step per grid

function emptyAnswers() {
  return Object.fromEntries(ABOUT_YOU.map(([key]) => [key, ""]));
}

function Progress({ step }) {
  return (
    <div className="progress" aria-label={`Step ${step} of ${STEPS}`}>
      <div className="progress-bar" style={{ "--done": `${(step / STEPS) * 100}%` }} />
      <span>
        Step {step} of {STEPS}
      </span>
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
              <button
                type="button"
                aria-pressed={answers[key] === choice}
                key={choice}
                className={answers[key] === choice ? "chip selected" : "chip"}
                onClick={() => setAnswer(key, choice)}
              >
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
  const order = options
    .map(([option]) => option)
    .filter((option) => answers[`${grid}_${option}`])
    .sort((a, b) => answers[`${grid}_${a}`] - answers[`${grid}_${b}`]);

  function tap(option) {
    const next = order.includes(option) ? order.filter((o) => o !== option) : [...order, option];
    setAnswers((current) => {
      const updated = { ...current };
      options.forEach(([o]) => delete updated[`${grid}_${o}`]);
      next.forEach((o, i) => {
        updated[`${grid}_${o}`] = i + 1;
      });
      return updated;
    });
  }

  return (
    <>
      <h2>{title}</h2>
      <p className="hint">Tap them from favorite to least favorite. Tap again to undo.</p>
      <div className="rank-list">
        {options.map(([option, label], i) => {
          const rank = answers[`${grid}_${option}`];
          return (
            <button
              type="button"
              key={option}
              aria-pressed={!!rank}
              className={rank ? "rank-option ranked" : "rank-option"}
              onClick={() => tap(option)}
            >
              <Tile index={GRIDS.findIndex((g) => g[0] === grid) * 4 + i} />
              <span className="rank-badge">{rank || ""}</span>
              {label}
            </button>
          );
        })}
      </div>
    </>
  );
}

export default function Quiz({ finish, busy }) {
  const [answers, setAnswers] = useState(emptyAnswers);
  const [step, setStep] = useState(1);
  const grid = GRIDS[step - 2];
  const ready = !grid
    ? ABOUT_YOU.every(([key]) => answers[key])
    : grid[2].every(([key]) => answers[grid[0] + "_" + key]);
  function move(delta) {
    setStep((s) => s + delta);
    document.querySelector("dialog")?.scrollTo(0, 0);
  }
  return (
    <div className="quiz">
      <Progress step={step} />
      {!grid ? (
        <AboutYou answers={answers} setAnswer={(key, value) => setAnswers({ ...answers, [key]: value })} />
      ) : (
        <RankGrid
          grid={grid[0]}
          title={grid[1]}
          options={grid[2]}
          answers={answers}
          setAnswers={setAnswers}
        />
      )}
      {step === 1 && (
        <p className="hint privacy">
          Your answers stay private. We use them with ratings of suggested products to improve matches.
        </p>
      )}
      <div className="actions">
        {step > 1 && (
          <button onClick={() => move(-1)} className="plain">
            <ArrowLeft /> Back
          </button>
        )}
        <button
          className="primary"
          disabled={!ready || busy}
          onClick={step < STEPS ? () => move(1) : () => finish(answers)}
        >
          {step < STEPS ? "Next" : busy ? "Finding matches…" : "See my matches"} <ArrowRight />
        </button>
      </div>
    </div>
  );
}
