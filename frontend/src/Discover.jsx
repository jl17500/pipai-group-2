import { useEmptySearch } from "./pilot";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  Bubbles,
  Droplet,
  Droplets,
  Flame,
  LayoutGrid,
  PerfumeBottle,
  Shirt,
  SlidersHorizontal,
  SoapDispenserDroplet,
  Sparkles,
  Star,
  SprayCan,
  Wind,
  X,
} from "lucide-react";
import { Tile } from "./Art";
import { notePhoto } from "./scents";
import { bestMatch, categories, personalPicks, search } from "./catalog";
import { useApp } from "./store";
import { hasBudget, invalidBudget, noBudget, priced } from "./pricing";
import { Empty, Modal, SearchBox, PriceRange } from "./UI";
import { Grid } from "./Product";
import { EditPerfumeStyle } from "./PerfumeStyle";

const icons = {
  all: LayoutGrid,
  perfume: PerfumeBottle,
  shampoo: Bubbles,
  lotion: SoapDispenserDroplet,
  oil: Droplet,
  wash: Droplets,
  candle: Flame,
  mist: Wind,
  conditioner: Bubbles,
  deodorant: SprayCan,
  laundry: Shirt,
  soap: Bubbles,
  aftershave: Droplet,
  styling: Sparkles,
};
function Hero({ personal = false }) {
  const { profile, open, go } = useApp();
  const showAccount = profile.resultsLocked || profile.needsEmail;
  const action = profile.needsEmail ? "Add email"
    : profile.family || profile.resultsLocked ? "See my matches"
    : profile.needsQuiz ? "Finish the quiz" : "Take the scent quiz";
  return (
    <section className={personal ? "hero personal" : "hero"}>
      {personal ? (
        <div className="mosaic">
          {[8, 9, 12, 11].map((i) => (
            <Tile index={i} key={i} />
          ))}
        </div>
      ) : (
        <div className="hero-image" />
      )}
      <div className="intro">
        {profile.resultsLocked ? (
          <>
            <h1>Your matches <em>are ready.</em></h1>
            <p>{profile.needsEmail ? "Add your email to see your results." : "Sign up free or sign in to see your results."}</p>
          </>
        ) : personal ? (
          <>
            <h1>
              Build your <br />
              <em>scent profile.</em>
            </h1>
            <p>Rank familiar scents, then fine-tune your matches in six quick steps.</p>
          </>
        ) : (
          <>
            <h1>
              Find your <br />
              <em>signature scent.</em>
            </h1>
            <p>Discover scents you’ll love, from everyday essentials to fine fragrance.</p>
          </>
        )}
        <button className="primary" onClick={() => profile.family ? go("matches") : open(showAccount ? "account" : "quiz")}>
          <Sparkles />
          {action}
          <ArrowRight />
        </button>
      </div>
    </section>
  );
}

export function LoadingGrid() {
  return (
    <div className="grid loading-grid" role="status" aria-label="Loading scents">
      {Array.from({ length: 10 }, (_, i) => (
        <div key={i} aria-hidden="true">
          <span className="art" />
          <span />
          <span />
        </div>
      ))}
    </div>
  );
}

const batchSize = 20;

export function Discover({ brandPath }) {
  const { products: catalog, rated, profile } = useApp();
  const products = useMemo(
    () =>
      brandPath
        ? catalog.filter((p) => p.brand && encodeURIComponent(p.brand.toLowerCase()) === brandPath)
        : catalog,
    [catalog, brandPath],
  );
  const groups = Object.entries(categories).filter(
    ([key]) => !brandPath || key === "all" || products.some((p) => p.category === key),
  );
  const [budget, setBudget] = useState(noBudget);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [family, setFamily] = useState("");
  const [compare, setCompare] = useState(false);
  const [hideTried, setHideTried] = useState(false);
  const [sort, setSort] = useState("Featured");
  const [more, setMore] = useState(false);
  const [filtering, setFiltering] = useState(false);
  const [limit, setLimit] = useState(batchSize);
  const nextBatch = useRef(null);
  const searching = Boolean(query.trim());
  useLayoutEffect(() => {
    // A phone keyboard may already have scrolled the search box into view.
    if (searching && !brandPath) window.scrollTo({ top: 0, behavior: "instant" });
  }, [searching, brandPath]);
  const matches = useMemo(
    () => search(products, query, category, family),
    [products, query, category, family],
  );
  useEmptySearch(
    query,
    category,
    query.trim().length >= 2 && products.length > 0 && !matches.length &&
      (!family || !search(products, query, category).length),
  );
  const visible = useMemo(() => {
    const results = priced(
      matches.filter((p) => !hideTried || !rated[p.id]),
      budget,
      compare,
      sort,
    );
    if (sort === "match") results.sort(bestMatch(profile));
    if (sort === "Name A–Z") results.sort((a, b) => a.name.localeCompare(b.name));
    if (sort === "Top review scores") results.sort((a, b) => (b.average || 0) - (a.average || 0));
    return results;
  }, [matches, hideTried, sort, rated, compare, budget, profile]);
  useEffect(() => {
    if (!nextBatch.current) return;
    // Recheck after each batch so tall viewports can fill without another scroll.
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          observer.disconnect();
          setLimit(limit + batchSize);
        }
      },
      { rootMargin: "0px 0px 480px" },
    );
    observer.observe(nextBatch.current);
    return () => observer.disconnect();
  }, [limit, visible.length]);
  const count =
    Number(category !== "all") +
    Number(hasBudget(budget)) +
    Number(compare) +
    Number(!!family) +
    Number(hideTried) +
    Number(sort !== "Featured");
  function clear() {
    setCategory("all");
    setQuery("");
    setFamily("");
    setSort("Featured");
    setHideTried(false);
    setCompare(false);
    setBudget(noBudget);
    setLimit(batchSize);
  }
  return (
    <>
      {brandPath ? (
        <div className="brand-title">
          <a className="link" href="#discover">
            <ArrowRight /> Discover
          </a>
          <h1>{products[0]?.brand || "Brand unavailable"}</h1>
        </div>
      ) : !searching ? (
        <Hero />
      ) : null}
      <section className="explore" aria-label="Explore scents">
        <div className="toolbar">
          <h2>
            {brandPath
              ? products.length + (products.length === 1 ? " product" : " products")
              : "Explore scents"}
          </h2>
          <SearchBox
            placeholder={brandPath ? "Search this brand…" : undefined}
            value={query}
            onChange={(q) => {
              setQuery(q);
              setLimit(batchSize);
            }}
          />
          <button className={"filters chip" + (count ? " selected" : "")} onClick={() => setFiltering(true)}>
            <SlidersHorizontal /> Filters{count ? " (" + count + ")" : ""}
          </button>
        </div>
        <div className="categories" aria-label="Categories">
          {groups.map(([key, name]) => {
            const Icon = icons[key];
            return (
              <button
                key={key}
                className={"chip category " + key}
                aria-pressed={category === key}
                onClick={(e) => {
                  setCategory(key);
                  setLimit(batchSize);
                  e.currentTarget.scrollIntoView({ inline: "nearest", block: "nearest" });
                }}
              >
                <Icon />
                {name}
              </button>
            );
          })}
          {groups.length > 1 && (
            <button className="chip more-categories" onClick={() => setMore(true)}>
              More <ChevronDown />
            </button>
          )}
        </div>
        {more && (
          <Modal title="All categories" close={() => setMore(false)}>
            <h2>All categories</h2>
            <div className="choices all-categories">
              {groups.map(([key, name]) => {
                const Icon = icons[key];
                return (
                  <button
                    key={key}
                    className="chip"
                    aria-pressed={category === key}
                    onClick={() => {
                      setCategory(key);
                      setMore(false);
                      setLimit(batchSize);
                    }}
                  >
                    <Icon />
                    {name}
                  </button>
                );
              })}
            </div>
          </Modal>
        )}
        {catalog.length > 0 && (query || count > 0) && (
          <div className="result-count">
            {visible.length.toLocaleString()} results
            {family && " · " + family}
            {budget.min && " · from $" + budget.min}
            {budget.max && " · up to $" + budget.max}
            <button className="link" onClick={clear}>
              Clear all
            </button>
          </div>
        )}
        {catalog.length ? (
          <Grid discover items={visible.slice(0, limit)} showMatch={sort === "match"} />
        ) : (
          <LoadingGrid />
        )}
        {brandPath && !visible.length && (
          <button className="link" onClick={clear}>
            No matches · Reset filters
          </button>
        )}
        {catalog.length > 0 && !brandPath && !visible.length && (
          <Empty
            title="No scents found"
            text="Try another brand, note or category."
            action="Clear filters"
            click={clear}
          />
        )}
        {visible.length > limit && <div className="next-batch" ref={nextBatch} aria-hidden="true" />}
        {filtering && (
          <Modal title="Filters" close={() => setFiltering(false)}>
            <h2>Filters</h2>
            <div className="filter-pair">
              <label>
                Category
                <select
                  aria-label="Category"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setLimit(batchSize);
                  }}
                >
                  {groups.map(([key, name]) => (
                    <option key={key} value={key}>
                      {key === "all" ? "All categories" : name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Sort by
                <select
                  aria-label="Sort by"
                  value={sort}
                  onChange={(e) => {
                    setSort(e.target.value);
                    setLimit(batchSize);
                  }}
                >
                  {["Featured", "Name A–Z", "Top review scores"].map((o) => (
                    <option key={o}>{o}</option>
                  ))}
                  {(profile.estimates || profile.personal) && <option value="match">Best match</option>}
                  <option value="price">Lowest price</option>
                  <option value="high">Highest price</option>
                </select>
              </label>
            </div>
            <PriceRange
              value={budget}
              onChange={(v) => {
                setBudget(v);
                setLimit(batchSize);
              }}
            />
            <h3>Scent family</h3>
            <div className="choices">
              {["", "fresh", "floral", "sweet", "woody"].map((f) => (
                <button
                  className="chip capitalize"
                  key={f}
                  aria-pressed={family === f}
                  onClick={() => {
                    setFamily(f);
                    setLimit(batchSize);
                  }}
                >
                  {f || "All"}
                </button>
              ))}
            </div>
            <label className="toggle">
              <input
                type="checkbox"
                checked={hideTried}
                onChange={() => {
                  setHideTried(!hideTried);
                  setLimit(batchSize);
                }}
              />
              Hide scents I’ve tried
            </label>
            <label className="toggle">
              <input
                type="checkbox"
                checked={compare}
                onChange={() => {
                  setCompare(!compare);
                  setLimit(batchSize);
                }}
              />
              Compare prices across stores
            </label>
            <div className="actions">
              <button className="link" onClick={clear}>
                Clear all
              </button>
              <button
                className="primary"
                disabled={invalidBudget(budget)}
                onClick={() => setFiltering(false)}
              >
                Show {visible.length.toLocaleString()} results
              </button>
            </div>
          </Modal>
        )}
      </section>
    </>
  );
}

const signature = {
  clean_linen: ["Clean linen", "linen"],
  fresh_flowers: ["Fresh flowers", "floral"],
  leather: ["Leather", "leather"],
  coconut: ["Coconut", "coconut"],
  air_after_rain: ["Rain", "rain"],
  spring_garden: ["Spring garden", "green"],
  cabin_wood_fire: ["Wood fire", "smoky"],
  bakery: ["Bakery", "caramel"],
  bergamot_lemon: ["Lemon & bergamot", "bergamot"],
  rose_peony: ["Rose & peony", "rose"],
  cedar_sandalwood: ["Cedar & sandalwood", "sandalwood"],
  vanilla_tonka: ["Vanilla & tonka", "vanilla"],
};

// Before sign-up: the person's own quiz picks, with no products or scores.
export function ProfilePreview({ preview }) {
  const picks = preview.firstChoices.map((key) => signature[key]).filter(Boolean);
  return (
    <div className="locked-preview">
      <div>
        <strong className="capitalize">{preview.families.join(" & ")}</strong>
        {picks.length > 0 && (
          <p>
            {picks.map(([name], i) => (
              <span key={name}>{i > 0 && " · "}<span className="nowrap">{name}</span></span>
            ))}
          </p>
        )}
      </div>
      <div className="signature-notes" aria-hidden="true">
        {picks.map(([, note]) => (
          <img key={note} alt="" src={notePhoto(note)} />
        ))}
      </div>
    </div>
  );
}

function ScentProfile({ profile }) {
  const picks = (profile.firstChoices || []).map((key) => signature[key]).filter(Boolean);
  return (
    <div className="profile-banner">
      <div className="signature-copy">
        <small>
          <Sparkles aria-hidden="true" /> Your scent profile
        </small>
        <h1 tabIndex={-1} className="capitalize">
          {(profile.families || [profile.family]).join(" & ")}
        </h1>
        {picks.length > 0 && <p>{picks.map(([name]) => name).join(" · ")}</p>}
        {profile.preferences && <EditPerfumeStyle value={profile.preferences.perfumeStyle} />}
      </div>
      <div className="signature-notes" aria-hidden="true">
        {picks.map(([, note]) => (
          <img key={note} alt="" src={notePhoto(note)} />
        ))}
      </div>
    </div>
  );
}

export function Matches() {
  const { profile, products, byId, open, update, busy } = useApp();
  const [routine, setRoutine] = useState("all");
  const picks = personalPicks(products, profile, routine);
  const matches = profile.matches?.filter((m) => byId[m.id]);
  return (
    <section className="page match-page">
      {!matches ? (
        <Hero personal />
      ) : (
        <>
          <ScentProfile profile={profile} />
          <div className="title match-heading">
            <h2>Your matches</h2>
            {profile.ratings.length < 5 && !profile.ratingPromptHidden && !profile.isTest && (
              <div className="rating-prompt">
                <button className="link" onClick={() => open("log")}>
                  <Star aria-hidden="true" /> Rate a scent you know
                </button>
                <span className="hint" role="status">{profile.ratings.length} of 5 rated</span>
                <button className="dismiss-prompt" aria-label="Dismiss rating reminder" disabled={busy}
                  onClick={() => update("feedback-settings", { hidePrompt: true })}>
                  <X aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
          <Grid items={matches.map((m) => byId[m.id])} matches={matches} />
          <button className="chip more" disabled={busy} onClick={() => update("matches", {})}>
            Show 5 more <ArrowRight />
          </button>
          <details>
            <summary>How are matches calculated?</summary>
            <p>
              A 90% match means an estimated 4.5 out of 5. The quiz model learned from simulated ratings. Your
              ratings refine matches using patterns from perfume and candle reviews. Estimates for other
              categories are experimental.
            </p>
          </details>
        </>
      )}
      {matches && (
        <>
          <div className="title routine">
            <h2>{profile.family ? "Across your routine" : "Inspired by your ratings"}</h2>
            <select aria-label="Choose category" value={routine} onChange={(e) => setRoutine(e.target.value)}>
              {Object.entries(categories).map(([key, label]) => (
                <option key={key} value={key}>
                  {key === "all" ? (profile.family ? "Daily care" : "All categories") : label}
                </option>
              ))}
            </select>
          </div>
          {picks.length ? <Grid items={picks} showMatch /> : <p>Try another category or rate a favorite.</p>}
        </>
      )}
      {!profile.ratings.length && !matches && !profile.resultsLocked && (
        <Empty
          title="Start with a scent you know"
          text="Rate a few favorites to see related picks here."
          action="Log a scent"
          click={() => open("log")}
        />
      )}
    </section>
  );
}
