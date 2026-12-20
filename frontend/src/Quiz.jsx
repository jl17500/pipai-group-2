import { FormError } from "./UI";
import { useLayoutEffect, useState } from "react";
import { compareFour, tiedFamilies } from "./quizChoices";
import { categories } from "./catalog";
import { useApp } from "./store";
import { Tile } from "./Art";
import { PerfumeStyle } from "./PerfumeStyle";
import { ArrowRight, ArrowLeft } from "lucide-react";

// The Find Your Scent survey (model/INTEGRATION.md, section 3).
const ABOUT_YOU = [
  ["gender", "Gender", ["Male", "Female", "Prefer not to say"]],
  ["age_range", "Age range", ["Under 18", "18-20", "21-24", "25-35", "Over 35"]],
  ["employment", "Occupation", ["Student", "Professional", "Other"]],
  ["wear_frequency", "How often do you wear fragrance?", ["Everyday", "Special occasions", "Never"]],
];

function OptionalProfile({ answers, setAnswers, guest }) {
  function toggle(field, choice) {
    const updated = { ...answers };
    if (updated[field] === choice) delete updated[field];
    else updated[field] = choice;
    setAnswers(updated);
  }
  return (
    <>
      <h2>A little about you</h2>
      <p className="hint">
        Both answers are optional. We save them to compare results across groups.
        They won’t change your matches.
      </p>
      {[
        ["gender", "Gender", ["Woman", "Man", "Nonbinary", "Another gender"]],
        ["age_range", "Age range", ["Under 18", "18-20", "21-24", "25-35", "Over 35"]],
      ].map(([field, label, choices]) => (
        <fieldset className="quiz-group" key={field}>
          <legend>{label}</legend>
          <div className={"profile-options " + field}>
            {choices.map((choice) => (
              <button
                key={choice}
                className="chip"
                aria-pressed={answers[field] === choice}
                onClick={() => toggle(field, choice)}
              >
                {choice}
              </button>
            ))}
          </div>
        </fieldset>
      ))}
      <p className="hint">Tap a choice again to clear it.</p>
      {guest && <p className="hint">Next, sign up or sign in to see your matches.</p>}
    </>
  );
}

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
      ["bergamot_lemon", "Lemon & bergamot", "Bright, zesty citrus"],
      ["rose_peony", "Rose & peony", "Soft, dewy petals"],
      ["cedar_sandalwood", "Cedar & sandalwood", "Smooth, dry woods"],
      ["vanilla_tonka", "Vanilla & tonka bean", "Sweet, warm and nutty"],
    ],
  ],
];

const OPTIONAL_STEPS = ["style", "preferences", "profile"];
const modeParam = new URLSearchParams(location.search).get("mode");
const mode = ["pairs", "classic"].includes(modeParam) ? modeParam : "rank";

function emptyAnswers() {
  return Object.fromEntries(ABOUT_YOU.map(([key]) => [key, ""]));
}

function Progress({ step, total }) {
  return (
    <div data-watch="quiz_open" className="progress" aria-live="polite">
      <div className="progress-bar" style={{ "--done": (step / total) * 100 + "%" }} />
      <span>Step {step} of {total}</span>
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
        {options.map(([option, label, description], i) => {
          const rank = answers[`${grid}_${option}`];
          return (
            <button
              type="button"
              key={option}
              aria-pressed={!!rank}
              aria-label={rank ? `${label}, rank ${rank}` : done ? `${label}, fourth by default` : label}
              aria-describedby={description ? option : undefined}
              disabled={done && !rank}
              className={rank ? "rank-option ranked" : "rank-option"}
              onClick={() => tap(option)}
            >
              <Tile index={GRIDS.findIndex((g) => g[0] === grid) * 4 + i} />
              <span className="rank-badge">{rank || (done ? options.length : "")}</span>
              <span>
                {label}
                {description && <span className="note-description" id={option}>{description}</span>}
              </span>
            </button>
          );
        })}
      </div>
    </>
  );
}

function PairGrid({ grid, picks, change }) {
  const [name, , options] = grid;
  const { pair, ranked } = compareFour(picks);
  const label = (i) => options[i][1];
  return (
    <>
      <h2>{ranked ? "Your order" : "Which do you prefer?"}</h2>
      <p className="hint" aria-live="polite">
        {ranked ? "Favorite first" : "Pick the one you’d rather smell."}
      </p>
      {pair ? (
        <div className="pair-options" key={picks.length}>
          {pair.map((i) => (
            <button key={i} onClick={() => change([...picks, i])}>
              <Tile index={GRIDS.findIndex((g) => g[0] === name) * 4 + i} />
              {label(i)}
            </button>
          ))}
        </div>
      ) : (
        <ol className="pair-results">
          {ranked.map((i) => (
            <li key={i}>
              <Tile index={GRIDS.findIndex((g) => g[0] === name) * 4 + i} />
              {label(i)}
            </li>
          ))}
        </ol>
      )}
      {picks.length > 0 && (
        <button className="link undo-pair" onClick={() => change(picks.slice(0, -1))}>
          Undo last choice
        </button>
      )}
    </>
  );
}

const skipNotes = [
  "vanilla",
  "coconut",
  "rose",
  "citrus",
  "lavender",
  "musk",
  "smoke",
  "patchouli",
  "mint",
  "sandalwood",
  "leather",
  "coffee",
];

function SkipNotes({ prefs, change, scope, setScope }) {
  const selected = prefs.avoid[scope] || [];
  const toggle = (note) => {
    const avoid = { ...prefs.avoid };
    const next = selected.includes(note) ? selected.filter((n) => n !== note) : [...selected, note];
    if (next.length) avoid[scope] = next;
    else delete avoid[scope];
    change({ avoid });
  };
  return (
    <>
      <h2>Fine-tune your matches</h2>
      <p className="hint">Optional. Skip products with these notes.</p>
      <label className="scope-label">
        Notes to skip
        <select aria-label="Skip notes in" value={scope} onChange={(e) => setScope(e.target.value)}>
          {Object.entries(categories).map(([key, label]) => (
            <option value={key} key={key}>
              {key === "all" ? "All products" : label}
            </option>
          ))}
        </select>
      </label>
      <div className="skip-notes" role="group" aria-label="Notes to skip">
        {skipNotes.map((note) => (
          <button
            key={note}
            className="chip capitalize"
            aria-pressed={selected.includes(note)}
            onClick={() => toggle(note)}
          >
            {note}
          </button>
        ))}
      </div>
      {Object.entries(prefs.avoid)
        .filter(([key]) => key !== scope)
        .map(([key, notes]) => (
          <button className="link rule-summary" key={key} onClick={() => setScope(key)}>
            {key === "all" ? "All products" : categories[key]} · {notes.join(", ")}
          </button>
        ))}
    </>
  );
}

function StyleQuestion({ prefs, change, ties }) {
  return (
    <>
      <h2>Which perfumes would you like to see?</h2>
      <p className="hint">Optional. You can change this filter later.</p>
      <PerfumeStyle value={prefs.perfumeStyle} onChange={(perfumeStyle) => change({ perfumeStyle })} />
      {ties.length > 1 && (
        <fieldset className="quiz-group">
          <legend>These scents tied. Have a favorite?</legend>
          <div className="choices family-tie">
            {ties.map((family) => (
              <button
                key={family}
                className="chip capitalize"
                aria-pressed={prefs.lean === family}
                onClick={() => change({ lean: prefs.lean === family ? null : family })}
              >
                {family}
              </button>
            ))}
          </div>
        </fieldset>
      )}
    </>
  );
}

function CandleStrength({ strength, change }) {
  return (
    <fieldset className="quiz-group">
      <legend>Candle strength</legend>
      <div className="choices quiz-strength">
        {[["any", "Any"], ["subtle", "Subtle"], ["bold", "Bold"]].map(([value, label]) => (
          <button
            key={value}
            className="chip"
            aria-pressed={strength === value}
            onClick={() => change({ strength: value })}
          >
            {label}
          </button>
        ))}
      </div>
      <p className="hint" aria-live="polite">
        {strength === "subtle" ? "We’ll skip candles described as strong."
          : strength === "bold" ? "We’ll favor stronger candles when scores tie."
          : "We’ll include candles of any strength."}
      </p>
    </fieldset>
  );
}

export default function Quiz({ draft, step, next, finish, busy }) {
  const { profile } = useApp();
  const classic = mode === "classic";
  const [answers, setAnswers] = useState(() => draft.answers ?? (classic ? emptyAnswers() : {}));
  const [pairs, setPairs] = useState(() => draft.pairs ?? {});
  const [prefs, setPrefs] = useState(
    () =>
      draft.prefs ?? {
        mode,
        lean: null,
        avoid: profile.preferences?.avoid ?? {},
        strength: profile.preferences?.strength ?? "any",
      },
  );
  const [profileAnswers, setProfileAnswers] = useState(() => draft.profileAnswers ?? {});
  const [scope, setScope] = useState(() => draft.scope ?? "all");
  const perfumeStyle = prefs.perfumeStyle ?? profile.preferences?.perfumeStyle ?? "any";
  const [error, setError] = useState("");
  useLayoutEffect(() => {
    Object.assign(draft, { answers, pairs, prefs, scope, profileAnswers });
    setError("");
  }, [draft, answers, step, pairs, prefs, scope, profileAnswers]);
  useLayoutEffect(() => {
    document.querySelector("dialog.quiz")?.scrollTo(0, 0);
  }, [step]);
  const grid = GRIDS[step - (classic ? 2 : 1)];
  const completed = completeRanks(answers);
  const ties = tiedFamilies(GRIDS, completed);
  const screen = classic ? null : OPTIONAL_STEPS[step - GRIDS.length - 1];
  const total = GRIDS.length + (classic ? 1 : OPTIONAL_STEPS.length);
  const last = step === total;
  const change = (values) => setPrefs({ ...prefs, ...values });
  const ready = !grid
    ? !classic || ABOUT_YOU.every(([key]) => answers[key])
    : grid[2].filter(([key]) => answers[grid[0] + "_" + key]).length === grid[2].length - 1;
  function changePairs(picks) {
    const [key, , options] = grid;
    setPairs({ ...pairs, [key]: picks });
    const { ranked } = compareFour(picks);
    const updated = { ...answers };
    options.forEach(([option]) => delete updated[key + "_" + option]);
    ranked?.slice(0, 3).forEach((i, pos) => (updated[key + "_" + options[i][0]] = pos + 1));
    setAnswers(updated);
  }
  const finishLabel = classic
    ? (!profile.username || profile.needsEmail ? "Finish quiz" : "See my matches")
    : "Reveal my matches";
  function submit() {
    setError("");
    // Back followed by Finish now must not send answers from the hidden last screen.
    if (screen === "profile" && Object.keys(profileAnswers).length) completed.demographics = profileAnswers;
    if (!classic)
      completed.preferences = {
        ...prefs,
        perfumeStyle,
        lean: ties.length > 1 && ties.includes(prefs.lean) ? prefs.lean : null,
      };
    finish(completed, setError);
  }
  return (
    <div className="quiz">
      <Progress step={step} total={total} />
      {!grid ? (
        classic ? (
          <AboutYou answers={answers} setAnswer={(key, value) => setAnswers({ ...answers, [key]: value })} />
        ) : screen === "profile" ? (
          <OptionalProfile answers={profileAnswers} setAnswers={setProfileAnswers} guest={!profile.username} />
        ) : (
          <div className="quiz-prefs">
            {screen === "style" ? (
              <StyleQuestion prefs={{ ...prefs, perfumeStyle }} change={change} ties={ties} />
            ) : (
              <>
                <SkipNotes prefs={prefs} change={change} scope={scope} setScope={setScope} />
                <CandleStrength strength={prefs.strength} change={change} />
              </>
            )}
          </div>
        )
      ) : mode === "pairs" ? (
        <PairGrid grid={grid} picks={pairs[grid[0]] || []} change={changePairs} />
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
          {profile.needsQuiz
            ? "Finish the quiz to complete your account."
            : !profile.username
              ? "Take the quiz, then create a free account with your email to see your matches."
              : "Your answers stay private."}
        </p>
      )}
      <FormError message={error} />
      <div className="actions">
        {step > 1 && (
          <button onClick={() => history.back()} className="plain">
            <ArrowLeft /> Back
          </button>
        )}
        {screen && !last && (
          <button className="plain" disabled={busy} onClick={submit}>Finish now</button>
        )}
        <button className="primary" disabled={!ready || busy} onClick={last ? submit : next}>
          {busy ? "Saving…" : last ? finishLabel : "Next"} <ArrowRight />
        </button>
      </div>
    </div>
  );
}
