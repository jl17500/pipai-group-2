import { FormError } from "./UI";
import { useLayoutEffect, useState } from "react";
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
    "Which smells do you love?",
    [
      ["air_after_rain", "Air after rain"],
      ["spring_garden", "Spring garden"],
      ["cabin_wood_fire", "Wood fire"],
      ["bakery", "Bakery"],
    ],
  ],
  [
    "perfume",
    "Which notes do you like most?",
    [
      ["bergamot_lemon", "Lemon & bergamot"],
      ["rose_peony", "Rose & peony"],
      ["cedar_sandalwood", "Cedar & sandalwood"],
      ["vanilla_tonka", "Vanilla & tonka bean"],
    ],
  ],
];

const STEPS = 1 + GRIDS.length; // about you, then one step per grid

function emptyAnswers() {
  return Object.fromEntries(ABOUT_YOU.map(([key]) => [key, ""]));
}

function Progress({ step }) {
  return (
    <div data-watch="quiz_open" className="progress" aria-label={`Step ${step} of ${STEPS}`}>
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

// The fourth choice is implied. Keep it out of state so undo works on Back, too.
function completeRanks(answers) {
  const payload = { ...answers };
  for (const [grid, , options] of GRIDS) {
    for (const [option] of options) {
      payload[`${grid}_${option}`] ??= options.length;
    }
  }
  return payload;
}

function RankGrid({ grid, title, options, answers, setAnswers }) {
  const order = options
    .map(([option]) => option)
    .filter((option) => answers[`${grid}_${option}`])
    .sort((a, b) => answers[`${grid}_${a}`] - answers[`${grid}_${b}`]);

  const done = order.length === options.length - 1;
  function tap(option) {
    if (done && !order.includes(option)) return;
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
      <p className="hint" aria-live="polite">
        {done
          ? "Last place filled in. Tap a pick to change it."
          : "Pick your top three in order, favorite first."}
      </p>
      <div className="rank-list">
        {options.map(([option, label], i) => {
          const rank = answers[`${grid}_${option}`];
          return (
            <button
              type="button"
              key={option}
              aria-pressed={!!rank}
              aria-label={rank ? `${label}, rank ${rank}` : done ? `${label}, fourth by default` : label}
              disabled={done && !rank}
              className={rank ? "rank-option ranked" : "rank-option"}
              onClick={() => tap(option)}
            >
              <Tile index={GRIDS.findIndex((g) => g[0] === grid) * 4 + i} />
              <span className="rank-badge">{rank || (done ? options.length : "")}</span>
              {label}
            </button>
          );
        })}
      </div>
    </>
  );
}

export default function Quiz({ draft, step, next, finish, busy }) {
  const [answers, setAnswers] = useState(() => draft.answers ?? emptyAnswers());
  const [error, setError] = useState("");
  useLayoutEffect(() => {
    draft.answers = answers;
    setError("");
  }, [draft, answers, step]);
  useLayoutEffect(() => {
    document.querySelector("dialog.quiz")?.scrollTo(0, 0);
  }, [step]);
  const grid = GRIDS[step - 2];
  const ready = !grid
    ? ABOUT_YOU.every(([key]) => answers[key])
    : grid[2].filter(([key]) => answers[grid[0] + "_" + key]).length === grid[2].length - 1;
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
      <FormError message={error} />
      <div className="actions">
        {step > 1 && (
          <button onClick={() => history.back()} className="plain">
            <ArrowLeft /> Back
          </button>
        )}
        <button
          className="primary"
          disabled={!ready || busy}
          onClick={
            step < STEPS
              ? next
              : () => {
                  setError("");
                  finish(completeRanks(answers), setError);
                }
          }
        >
          {step < STEPS ? "Next" : busy ? "Finding matches…" : "See my matches"} <ArrowRight />
        </button>
      </div>
    </div>
  );
}
