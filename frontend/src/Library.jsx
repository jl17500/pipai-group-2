import { Art } from "./Art";
import { notePhoto } from "./scents";
import { useEffect, useRef, useState } from "react";
import {
  Check,
  UsersRound,
  UserPlus,
  Settings2,
  RotateCw,
  Bookmark,
  ChevronRight,
  Heart,
  List,
  LayoutGrid,
  EllipsisVertical,
  SlidersHorizontal,
  ShoppingBag,
  Plus,
  Star,
} from "lucide-react";
import { bestMatch, categories, scoreFor, search } from "./catalog";
import { useApp } from "./store";
import { hasBudget, noBudget, priced, money } from "./pricing";
import { ComparisonSetting, Empty, FormError, SearchBox, PriceRange } from "./UI";
import { Row, Grid } from "./Product";
import { ProfilePreview } from "./Discover";

const dateText = (value) =>
  new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
function ListItem({ p, showMatch, position }) {
  const { profile, rated, open, update, busy } = useApp();
  const [menu, setMenu] = useState(false);
  const saved = profile.saved.includes(p.id);
  const stars = rated[p.id]?.stars;
  const estimate = showMatch && scoreFor(profile, p);
  function jump(section) {
    setMenu(false);
    open("detail", p.id, section, p.deal?.size);
  }
  return (
    <div className="entry list-item">
      <button className="row" onClick={() => jump()}>
        <span className="list-art">
          <Art p={p} />
          {estimate ? (
            <span className="score-badge" data-watch="score_seen" data-product={p.id} aria-label="Your match">
              {Math.round(estimate * 20)}%
            </span>
          ) : stars ? (
            <span className="score-badge stars-label">
              <Star />
              {stars.toFixed(1)}
            </span>
          ) : null}
        </span>
        <span className="identity">
          <strong>
            {position && <span className="rank-number">{position}. </span>}
            {p.name}
          </strong>
          <span className="list-meta">{[p.brand, categories[p.category]].filter(Boolean).join(" · ")}</span>
          <span className="descriptor">
            {showMatch
              ? [p.family, p.deal && money(p.deal.price), p.deal?.size].filter(Boolean).join(" · ")
              : dateText(rated[p.id].date)}
          </span>
        </span>
      </button>
      <div
        className="list-actions"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setMenu(false);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            setMenu(false);
            e.currentTarget.firstElementChild.focus();
          }
        }}
      >
        <button aria-expanded={menu} aria-label={"Options for " + p.name} onClick={() => setMenu(!menu)}>
          <EllipsisVertical />
        </button>
        {menu && (
          <div className="quick-menu">
            <button onClick={() => jump("rate")}>
              <Star />
              {stars ? "Edit rating" : "Rate scent"}
            </button>
            <button onClick={() => jump("shop")}>
              <ShoppingBag />
              Compare prices
            </button>
            <button
              disabled={busy}
              onClick={() => {
                setMenu(false);
                update(
                  "bookmark",
                  { id: p.id, saved: !saved },
                  saved ? "Removed from Want to try" : "Saved to Want to try",
                );
              }}
            >
              <Bookmark />
              {saved ? "Remove bookmark" : "Want to try"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export function Lists() {
  const { profile, rated, byId, open, go, list, setList } = useApp();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [order, setOrder] = useState("");
  const [grid, setGrid] = useState(false);
  const [filters, setFilters] = useState(false);
  const [budget, setBudget] = useState(noBudget);
  function resetFilters() {
    setBudget(noBudget);
    setCategory("all");
    setQuery("");
    setOrder("");
    setFilters(false);
  }
  const tried = profile.ratings.map((r) => r.id);
  const favorites = tried.filter((id) => rated[id].stars >= 4.5);
  const ids = { saved: profile.saved, tried, favorites };
  const visible = priced(
    search(ids[list].map((id) => byId[id]).filter(Boolean), query, category),
    budget,
    false,
    order,
  );
  const ranked = order === "top" || (list === "favorites" && !order);

  if (ranked) visible.sort((a, b) => (rated[b.id]?.stars || 0) - (rated[a.id]?.stars || 0));
  if (order === "name") visible.sort((a, b) => a.name.localeCompare(b.name));

  if (order === "match") visible.sort(bestMatch(profile));
  return (
    <section className="page narrow">
      <div className="title">
        <h1>My lists</h1>
        <button className="chip" onClick={() => open("log")}>
          <Plus /> Add scent
        </button>
      </div>
      <div className="tabs">
        {[
          ["saved", Bookmark, "Want to try"],
          ["tried", Star, "Tried"],
          ["favorites", Heart, "Favorites"],
        ].map(([k, Icon, name]) => (
          <button
            key={k}
            aria-pressed={list === k}
            onClick={() => {
              setList(k);
              resetFilters();
            }}
          >
            <Icon />
            {name} · {ids[k].length}
          </button>
        ))}
      </div>
      {!!ids[list].length && (
        <>
          <div className="list-tools">
            <SearchBox value={query} onChange={setQuery} placeholder="Search list" />
            <button
              className="circle"
              aria-label="Filter and sort"
              aria-expanded={filters}
              aria-pressed={filters || category !== "all" || !!order || hasBudget(budget)}
              onClick={() => setFilters(!filters)}
            >
              <SlidersHorizontal />
            </button>
            <button
              className="circle"
              aria-label={grid ? "Show list" : "Show grid"}
              onClick={() => setGrid(!grid)}
            >
              {grid ? <List /> : <LayoutGrid />}
            </button>
          </div>
          {filters && (
            <>
              <div className="list-filters">
                <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
                  {Object.entries(categories).map(([k, v]) => (
                    <option key={k} value={k}>
                      {k === "all" ? "All categories" : v}
                    </option>
                  ))}
                </select>
                <select aria-label="Sort list" value={order} onChange={(e) => setOrder(e.target.value)}>
                  <option value="">{list === "favorites" ? "Top rated" : "Recent"}</option>
                  {list === "favorites" ? (
                    <option value="recent">Recent</option>
                  ) : (
                    <option value="top">Top rated</option>
                  )}
                  <option value="name">Name A–Z</option>
                  <option value="price">Lowest price</option>
                  <option value="high">Highest price</option>
                  {(profile.estimates || profile.personal) && <option value="match">Best match</option>}
                </select>
              </div>
              <PriceRange value={budget} onChange={setBudget} />
              <button className="link" onClick={resetFilters}>
                Clear filters
              </button>
            </>
          )}
        </>
      )}
      {list === "favorites" && ids[list].length > 0 && (
        <p className="hint">Scents you rated 4.5 stars or higher.</p>
      )}
      {grid && visible.length > 0 ? (
        <Grid items={visible} showMatch={list === "saved" || order === "match"} />
      ) : (
        visible.map((p, i) => (
          <ListItem key={p.id} p={p} showMatch={list === "saved"} position={ranked ? i + 1 : null} />
        ))
      )}
      {!visible.length &&
        (query || category !== "all" || hasBudget(budget) ? (
          <p>
            No results in this list.{" "}
            {!filters && (
              <button className="link" onClick={resetFilters}>
                Clear filters
              </button>
            )}
          </p>
        ) : list === "saved" ? (
          <Empty
            title="Save a scent for later"
            text="Tap the bookmark on any product to keep it here."
            action="Explore scents"
            click={() => go("discover")}
          />
        ) : (
          <Empty
            title={list === "tried" ? "What have you tried?" : "Find your favorites"}
            text="Log a scent and give it a rating."
            action="Log a scent"
            click={() => open("log")}
          />
        ))}
      {!profile.username && (
        <p className="notice">
          Using a guest library.{" "}
          <button className="link" onClick={() => open("account")}>
            Create an account
          </button>{" "}
          to keep your lists across devices.
        </p>
      )}
    </section>
  );
}

export function TestProfiles({ selectProfile }) {
  const { profile, busy } = useApp();
  return (
    <>
      <h2>Test profiles</h2>
      <p>Anyone with preview access can see and edit these sample libraries.</p>
      <div className="profile-picker">
        {profile.testProfiles.map(({ name, family, notes }) => {
          const selected = profile.isTest && profile.username === name;
          return (
            <button key={name} disabled={busy} aria-pressed={!!selected} onClick={() => selectProfile(name)}>
              <img className="note" alt="" src={notePhoto(notes.split(" & ")[0])} />
              <span>
                <strong className="capitalize">{name}</strong>
                <span>
                  {family} · {notes}
                </span>
              </span>
              {selected ? <Check /> : <ChevronRight />}
            </button>
          );
        })}
      </div>
      {profile.isTest && (
        <button className="link leave-test" disabled={busy} onClick={() => selectProfile(null)}>
          Exit test profile
        </button>
      )}
    </>
  );
}

function suggestedNames(emailName, family, suffix) {
  const scents = {
    fresh: ["mint", "rain", "lime"],
    woody: ["pine", "cedar", "moss"],
    floral: ["rose", "iris", "lily"],
    sweet: ["honey", "fig", "plum"],
  };
  const [first, second, third] = scents[family] || scents.fresh;
  const handle = emailName.replace(/[^a-z0-9_-]/g, "").slice(0, 10);
  const short = emailName.split(/[._-]/)[0].replace(/[^a-z0-9]/g, "").slice(0, 9 - first.length);
  return [...new Set([
    handle.length >= 3 && handle,
    short && short + "_" + first,
    second + "dew" + suffix,
    third + "mist" + suffix,
    first + "air" + suffix,
  ].filter(Boolean))].slice(0, 3);
}

export function Account({ selectProfile }) {
  const { profile, update, open, busy, go } = useApp();
  const [register, setRegister] = useState(true);
  const [authError, setAuthError] = useState("");
  const [emailName, setEmailName] = useState("");
  const [username, setUsername] = useState("");
  const [suffix] = useState(() => 10 + Math.floor(Math.random() * 90));
  const retake = profile.family && (
    <button className="switch-test" onClick={() => open("quiz")}>
      <RotateCw /> Retake scent quiz <ChevronRight />
    </button>
  );
  const switcher = profile.testProfiles && (
    <button className="switch-test" onClick={() => open("profiles")}>
      <UsersRound />
      {profile.isTest ? "Switch test profile" : "Try a test profile"}
      <ChevronRight />
    </button>
  );
  const signOut = (
    <button className="link" disabled={busy} onClick={async () => {
      if (await update("logout", {})) go("discover");
    }}>Sign out</button>
  );
  const emailInput = (
    <label>
      Email
      <input name="email" type="email" required maxLength={254} autoComplete="email"
        autoCapitalize="none" placeholder="you@example.com" />
    </label>
  );
  const manageAccount = !profile.isTest && (
    <details className="account-security">
      <summary>Account security and deletion</summary>
      <button className="link" disabled={busy} onClick={async () => {
        if (await update("logout-all", {})) go("discover");
      }}>Sign out on all devices</button>
      <form onSubmit={async (event) => {
        event.preventDefault();
        const fields = Object.fromEntries(new FormData(event.currentTarget));
        if (window.confirm("Permanently delete your account and its data? This cannot be undone.") &&
            await update("delete-account", fields, "Account deleted", setAuthError)) go("discover");
      }}>
        <p>Deletion removes your profile, quiz answers, ratings, lists and pilot records.</p>
        <label>Current password<input type="password" name="password" autoComplete="current-password" required /></label>
        <FormError message={authError} />
        <button className="link" disabled={busy}>Delete account permanently</button>
      </form>
    </details>
  );
  function continueSetup(next) {
    if (!next) return;
    if (next.needsQuiz) open("quiz");
    else if (!next.needsEmail) go("matches");
  }
  if (profile.needsEmail || profile.needsQuiz)
    return (
      <>
        <h2>Finish your account</h2>
        {profile.needsEmail ? (
          <form onInput={() => setAuthError("")} onSubmit={async (event) => {
            event.preventDefault();
            const fields = Object.fromEntries(new FormData(event.currentTarget));
            continueSetup(await update("email", fields, "", setAuthError));
          }}>
            <p>Add a private email to keep using @{profile.username}.</p>
            {emailInput}
            <FormError message={authError} />
            <button className="primary" disabled={busy}>Continue</button>
          </form>
        ) : (
          <button className="primary" onClick={() => open("quiz")}>Finish the scent quiz</button>
        )}
        {manageAccount}
        <p>{signOut}</p>
      </>
    );
  if (profile.username)
    return (
      <>
        <h2 className="account-name">@{profile.username}</h2>
        <p>
          {profile.ratings.length} tried · {profile.saved.length} saved
        </p>
        <button className="chip" onClick={() => go("lists")}>
          My lists <ChevronRight />
        </button>
        {retake}
        {switcher}
        {manageAccount}
        <h3>Privacy</h3>
        <ComparisonSetting />
        <label className="toggle">
          <input
            type="checkbox"
            checked={profile.sharing}
            disabled={busy}
            onChange={(e) => update("sharing", { public: e.target.checked }, "Privacy updated")}
          />
          Share my ratings
        </label>
        <p className="hint">
          {profile.isTest
            ? "Sharing shows ratings in the other test profiles’ feeds. Turning it off removes followers."
            : "When enabled, anyone with your username can follow you and see your latest 50 ratings and dates. Your bookmarks and quiz answers stay private. Turning sharing off removes your followers."}
        </p>
        {profile.isTest ? (
          <button className="primary" disabled={busy} onClick={() => selectProfile(null)}>
            Exit test profile
          </button>
        ) : (
          <button
            className="primary"
            disabled={busy}
            onClick={async () => {
              if (await update("logout", {})) go("discover");
            }}
          >
            Sign out
          </button>
        )}
      </>
    );
  const activity = profile.saved.length || profile.ratings.length;
  return (
    <>
      {retake}
      {switcher}
      {!(register && profile.preview) && <img className="account-mark" alt="" src="/scentbook.svg" />}
      <h2>{!register ? "Sign in" : profile.resultsLocked ? "Your matches are ready" : "Create a free account"}</h2>
      {register && profile.preview && <ProfilePreview preview={profile.preview} />}
      <p>
        {register
          ? profile.resultsLocked
            ? "Sign up free to see your results. Your email stays private."
            : "Next, take the scent quiz to finish your account."
          : profile.resultsLocked
            ? "This quiz will update your account’s matches. Your saved lists stay the same."
            : activity ? "Signing in opens your account’s library instead of this guest library."
              : "Welcome back to your scent library."}
      </p>
      <form
        onInput={(event) => {
          setAuthError("");
          const field = event.target;
          if (register && field.name === "email") {
            setEmailName(field.validity.valid ? field.value.split(/[@+]/)[0].toLowerCase() : "");
          }
        }}
        onSubmit={async (e) => {
          e.preventDefault();
          setAuthError("");
          const fields = Object.fromEntries(new FormData(e.currentTarget));
          if (!register && profile.resultsLocked) fields.useQuiz = true;
          continueSetup(await update(register ? "register" : "login", fields, "", setAuthError));
        }}
      >
        {register && emailInput}
        <label className={register ? "username-field" : undefined}>
          {register ? "Username" : "Email or username"}
          <input
            key={register ? "signup" : "signin"}
            name="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            minLength={3}
            maxLength={register ? 32 : 254}
            autoComplete="username"
            autoCapitalize="none"
            required
            placeholder={register ? "Your username" : "Email or username"}
          />
        </label>
        {register && (
          <div className="username-options" role="group" aria-label="Suggested usernames">
            {suggestedNames(emailName, profile.preview?.families?.[0], suffix).map((name) => (
              <button type="button" key={name} aria-pressed={username === name}
                onClick={() => { setUsername(name); setAuthError(""); }}>
                @{name}
              </button>
            ))}
          </div>
        )}
        <label>
          Password
          <input
            name="password"
            type="password"
            minLength={10}
            maxLength={128}
            autoComplete={register ? "new-password" : "current-password"}
            required
            placeholder="At least 10 characters"
          />
        </label>
        <FormError message={authError} />
        <button className="primary" disabled={busy}>
          {!register ? "Sign in" : profile.resultsLocked ? "Sign up free & see matches" : "Continue to quiz"}
        </button>
      </form>
      <p>
        {register ? "Have an account?" : "New here?"}{" "}
        <button
          className="link"
          disabled={busy}
          onClick={() => {
            setAuthError("");
            setEmailName("");
            setUsername("");
            setRegister(!register);
          }}
        >
          {register ? "Sign in" : "Create account"}
        </button>
      </p>
    </>
  );
}

export function Friends() {
  const { profile, open, update, busy, byId, rated } = useApp();
  const [person, setPerson] = useState("");
  const [shared, setShared] = useState(false);
  const [adding, setAdding] = useState(false);
  const [options, setOptions] = useState(false);
  const [limit, setLimit] = useState(10);
  const strip = useRef(null);
  useEffect(() => {
    if (!person) return;
    const button = strip.current?.querySelector('[aria-pressed="true"]');
    button?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [person]);
  function select(name) {
    setPerson(name);
    setShared(false);
    setOptions(false);
    setLimit(10);
  }
  if (profile.needsEmail || profile.needsQuiz)
    return <Empty title="Friends" text="Finish your account to follow friends."
      action="Continue" click={() => open("account")} />;
  if (!profile.username)
    return (
      <Empty
        title="Friends"
        text="Follow friends by username and see which scents they’ve rated. You choose whether to share yours."
        action="Create account or sign in"
        click={() => open("account")}
      />
    );
  const names = Object.keys(profile.friends);
  const selected = names.includes(person) ? person : "";
  const avatars = new Map(
    profile.isTest ? profile.testProfiles.map((p) => [p.name, notePhoto(p.notes.split(" & ")[0])]) : [],
  );
  const activity = (selected ? [selected] : names)
    .flatMap((name) => profile.friends[name].map((r) => ({ ...r, name })))
    .filter((r) => byId[r.id])
    .sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
  const common = activity.filter((r) => rated[r.id]);
  const rows = shared ? common : activity;
  const count = new Set(common.map((r) => r.id)).size;
  const similarity =
    selected && count
      ? Math.round(
          100 *
            (1 - common.reduce((sum, r) => sum + Math.abs(r.stars - rated[r.id].stars), 0) / (4.5 * count)),
        )
      : null;
  const showForm = adding || !names.length;
  return (
    <section className="page narrow friends-page">
      <div className="friends-head">
        <h1>Friends</h1>
        {!!names.length && (
          <button className="add-friend" aria-expanded={adding} onClick={() => setAdding(!adding)}>
            <UserPlus /> {adding ? "Cancel" : "Follow"}
          </button>
        )}
        <button className="circle" aria-label="My sharing settings" onClick={() => open("account")}>
          <Settings2 />
        </button>
      </div>
      {showForm && (
        <>
          <p>Enter a friend’s username to follow their shared ratings.</p>
          <form
            className="follow"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const username = form.username.value.trim().replace(/^@/, "").toLowerCase();
              if (await update("follow", { username, follow: true })) {
                select(username);
                setAdding(false);
                form.reset();
              }
            }}
          >
            <input
              name="username"
              aria-label="Friend’s username"
              placeholder="@username"
              required
              maxLength={33}
            />
            <button className="primary" disabled={busy}>
              Follow
            </button>
          </form>
        </>
      )}
      {!!names.length && (
        <>
          <div ref={strip} className="friend-strip" role="group" aria-label="Filter by friend">
            {["", ...names].map((name) => (
              <button
                key={name}
                aria-label={name ? "@" + name : "All activity"}
                aria-pressed={selected === name}
                onClick={() => select(name)}
              >
                <span className="friend-face">
                  {!name ? (
                    <UsersRound />
                  ) : avatars.get(name) ? (
                    <img alt="" src={avatars.get(name)} />
                  ) : (
                    name[0].toUpperCase()
                  )}
                </span>
                <span>{name || "All"}</span>
              </button>
            ))}
          </div>
          {selected && (
            <div className="taste-card">
              {similarity !== null && <strong className="taste-score">{similarity}%</strong>}
              <div>
                <h3>@{selected}</h3>
                <span>
                  {count
                    ? `Taste match · ${count} shared ${count === 1 ? "rating" : "ratings"}`
                    : "No scents rated by both of you"}
                </span>
              </div>
              <button
                aria-label={"Manage @" + selected}
                aria-expanded={options}
                onClick={() => setOptions(!options)}
              >
                <EllipsisVertical />
              </button>
              {options && (
                <button
                  className="unfollow"
                  disabled={busy}
                  onClick={async () => {
                    if (await update("follow", { username: selected, follow: false })) select("");
                  }}
                >
                  Unfollow @{selected}
                </button>
              )}
            </div>
          )}
          <div className="feed-filter" role="group" aria-label="Activity type">
            <button
              aria-pressed={!shared}
              onClick={() => {
                setShared(false);
                setLimit(10);
              }}
            >
              {selected ? "Activity" : "All activity"}
            </button>
            <button
              aria-pressed={shared}
              disabled={!count && !shared}
              onClick={() => {
                setShared(true);
                setLimit(10);
              }}
            >
              {selected ? "Both rated" : "Also rated by me"} · {count}
            </button>
          </div>
          {shared && selected && count > 0 && (
            <p className="taste-help">Closer star ratings give you a higher taste match.</p>
          )}
          {rows.slice(0, limit).map((r) => {
            const p = byId[r.id];
            return shared ? (
              <button className="row paired" key={r.name + ":" + r.id} onClick={() => open("detail", p.id)}>
                <Art p={p} />
                <span className="identity">
                  <strong>{p.name}</strong>
                  <span className="descriptor">{p.brand}</span>
                  <span className="paired-stars">
                    <span>
                      You <Star /> {rated[r.id].stars.toFixed(1)}
                    </span>
                    <span>
                      @{r.name} <Star /> {r.stars.toFixed(1)}
                    </span>
                  </span>
                </span>
                <ChevronRight />
              </button>
            ) : (
              <Row
                key={r.name + ":" + r.id}
                p={p}
                stars={r.stars}
                sub={(selected ? "" : "@" + r.name + " · ") + dateText(r.date)}
              />
            );
          })}
          {!rows.length && <p>{shared ? "No shared ratings" : "No ratings to show"}</p>}
          {rows.length > limit && (
            <button className="link more-activity" onClick={() => setLimit(limit + 10)}>
              Show {Math.min(10, rows.length - limit)} more
            </button>
          )}
        </>
      )}
    </section>
  );
}
