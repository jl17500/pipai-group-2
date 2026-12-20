import { track, ratingContext, useEmptySearch } from "./pilot";
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  Leaf,
  ShoppingBag,
  Bookmark,
  ChevronLeft,
  ChevronRight,
  Plus,
  RotateCw,
  Sparkles,
  Star,
} from "lucide-react";
import { Art } from "./Art";
import { notePhoto } from "./scents";
import { recommendations, categories, scoreFor, search, suggestedScents, matchReason } from "./catalog";
import { useApp } from "./store";
import { FormError, SearchBox } from "./UI";
import { money, shopLabel } from "./pricing";
import Prices from "./Prices";
import { Report } from "./Report";

const percent = (value) => Math.round(value * 20) + "% match";
export function Save({ p, full }) {
  const { profile, update, busy } = useApp();
  const saved = profile.saved.includes(p.id);
  return (
    <button
      className={full ? "chip save" : "circle save"}
      disabled={busy}
      aria-pressed={saved}
      aria-label={(saved ? "Remove from Want to try" : "Save to Want to try") + " · " + p.name}
      onClick={() =>
        update(
          "bookmark",
          { id: p.id, saved: !saved },
          saved ? "Removed from Want to try" : "Saved to Want to try",
        )
      }
    >
      <Bookmark fill={saved ? "currentColor" : "none"} />
      {full && (saved ? "Saved" : "Want to try")}
    </button>
  );
}

function Name({ p }) {
  return (
    <span className="identity">
      <small>{p.brand || categories[p.category]}</small>
      <strong>{p.name}</strong>
      <span className="descriptor">
        {p.brand && categories[p.category] + " · "}
        {p.family}
      </span>
    </span>
  );
}

function reviewLabel({ average, reviewCount }) {
  if (!Number.isFinite(average) || average <= 0 || average > 5) return null;
  if (!Number.isInteger(reviewCount) || reviewCount < 1) return null;
  return `${average.toFixed(1)} ★ (${reviewCount.toLocaleString("en-US")})`;
}

function ReviewLink({ p }) {
  const label = reviewLabel(p);
  if (!label) return null;
  const host = URL.canParse(p.url) ? new URL(p.url).hostname.replace(/^www\./, "") : "";
  const amazon = p.amazonParent || !p.url || host === "amazon.com";
  const domain = host === p.brand?.toLowerCase() + ".com" ? p.brand + ".com" : host;
  const source = amazon ? "Amazon" : domain || p.brand;
  const title = amazon ? "Amazon product reviews" : p.brand + " product reviews";
  return (
    <>
      {" · "}
      <a
        className="review-link"
        data-watch="reviews_seen"
        data-product={p.id}
        href={p.url || "https://www.amazon.com/dp/" + p.id}
        target="_blank"
        rel="noopener noreferrer"
        title={title + (p.amazonParent ? " · all listing variants" : "")}
      >
        <span>{label}</span> <small>· {source}{p.amazonParent && " · All variants"}</small>
      </a>
    </>
  );
}

function CardFooter({ p, discover }) {
  const { open } = useApp();
  const { deal } = p;
  if (deal) {
    const detail = deal.stores > 1 && !deal.rows[0].format ? deal.stores + " stores" : deal.size;
    return (
      <button className="card-footer price-jump" onClick={() => open("detail", p.id, "shop", deal.size)}>
        <b>{money(deal.price)}</b>{detail && " · " + detail} <ChevronRight />
      </button>
    );
  }
  if (!discover) return null;
  const label = reviewLabel(p);
  return label ? (
    <button
      className="card-footer card-review"
      data-watch="reviews_seen"
      data-product={p.id}
      onClick={() => open("detail", p.id)}
    >
      {label}
    </button>
  ) : (
    <button className="card-footer" onClick={() => open("detail", p.id, "shop")}>
      See where to buy <ChevronRight />
    </button>
  );
}

export function Grid({ items, matches, showMatch = false, discover = false }) {
  const { open, rated, update, busy, profile } = useApp();
  return (
    <div className="grid">
      {items.map((p, i) => {
        const match = matches?.[i],
          rating = rated[p.id];
        const prediction = match?.predicted ?? (showMatch ? scoreFor(profile, p) : null);
        return (
          <article className="card" data-product={p.id} key={p.id}>
            <button
              className="view"
              onClick={() => {
                if (match) track("recommendation_open", p.id);
                open("detail", p.id, null, p.deal?.size);
              }}
            >
              <Art p={p} />
              {prediction != null && (
                <span className="match" data-watch={match ? "impression" : "score_seen"} data-product={p.id}>
                  <Sparkles />
                  {percent(prediction)}
                </span>
              )}
              <Name p={p} />
              {rating && (
                <span className="stars-label">
                  <Star />
                  {rating.stars.toFixed(1)}
                </span>
              )}
            </button>
            <Save p={p} />
            <CardFooter p={p} discover={discover} />
            {match && (
              <>
                {match.wildcard && <small className="wild">Something different</small>}
                <div className="card-actions">
                  <button className="link" onClick={() => open("detail", p.id, "rate")}>
                    {rating ? "Edit rating" : "Rate"}
                  </button>
                  <button
                    className="plain"
                    disabled={busy}
                    onClick={() => update("matches", { swap: p.id }, "Match swapped")}
                  >
                    <RotateCw /> Swap
                  </button>
                </div>
              </>
            )}
          </article>
        );
      })}
    </div>
  );
}

function Rating({ p, onRated }) {
  const { profile, rated, busy, update } = useApp();
  const previous = rated[p.id]?.stars;
  // Only the log picker withholds the score. Product detail already displays it.
  const forecast = onRated && !previous ? scoreFor(profile, p) : null;
  const reveal = forecast != null;
  const [stars, setStars] = useState(rated[p.id]?.stars || 0);
  const [hover, setHover] = useState(0);
  const [ratingError, setRatingError] = useState("");
  async function rate(value) {
    setRatingError("");
    const saved = await update(
      "rate",
      { id: p.id, stars: value, ...ratingContext(p.id, onRated ? "log" : "detail", profile.comparePredictions) },
      !value ? "Rating removed" : previous ? "Rating updated" : reveal ? "" : "Added to Tried",
      (message) =>
        setRatingError((value ? "Couldn’t save your rating. " : "Couldn’t remove your rating. ") + message),
    );
    if (!saved) return;
    setStars(value || 0);
    const snapshot = saved.ratings.find((r) => r.id === p.id)?.firstPrediction;
    // An intervening change in another tab can make the local forecast stale.
    onRated?.(value, reveal && snapshot === forecast ? snapshot : null);
  }
  return (
    <section className="rating">
      <h3>{previous ? "Your rating" : "How did it smell?"}</h3>
      <p className="hint">Tap either half of a star to score it.</p>
      <div className="ratebar">
        <div className="stars" role="group" aria-label="Your rating" onMouseLeave={() => setHover(0)}>
          {Array.from({ length: 10 }, (_, i) => (i + 1) / 2).map((n) => (
            <button
              key={n}
              aria-label={n + " stars"}
              disabled={busy}
              aria-pressed={stars === n}
              className={n <= (hover || stars) ? "lit" : ""}
              onPointerEnter={(e) => {
                if (e.pointerType === "mouse") setHover(n);
              }}
              onClick={() => {
                setHover(0);
                setRatingError("");
                setStars(n);
              }}
            >
              <Star />
            </button>
          ))}
        </div>
        <b>{(hover || stars || 0).toFixed(1)}</b>
      </div>
      {ratingError && <FormError message={ratingError} />}
      <div className="actions">
        <button
          className="primary"
          onClick={() => rate(stars)}
          disabled={!stars || previous === stars || busy}
        >
          {previous ? "Update rating" : reveal ? "Save & see prediction" : "Save rating"}
        </button>
        {previous && (
          <button className="plain" disabled={busy} onClick={() => rate(null)}>
            Remove
          </button>
        )}
      </div>
    </section>
  );
}

function SharedNotes({ p }) {
  const { profile, byId, open } = useApp();
  const familiar = profile.ratings
    .filter((r) => r.id !== p.id && r.stars >= 4 && byId[r.id])
    .map((r) => ({ ...r, shared: p.notes.filter((note) => byId[r.id].notes.includes(note)) }))
    .filter((r) => r.shared.length)
    .sort((a, b) => b.shared.length - a.shared.length || b.stars - a.stars)[0];
  if (!familiar) return null;
  const item = byId[familiar.id];
  return (
    <button className="row shared-notes" onClick={() => open("detail", item.id)}>
      <Art p={item} />
      <span className="identity">
        <strong>{item.name}</strong>
        <span className="descriptor">
          {familiar.shared.length === 1 ? "Shared note" : "Shared notes"} · {familiar.shared.join(", ")}
        </span>
      </span>
      <span className="your-score">
        You rated
        <span className="stars-label">
          <Star aria-hidden="true" /> {familiar.stars.toFixed(1)}
        </span>
      </span>
    </button>
  );
}

const friendsPerPage = 4;

function FriendRatings({ friends }) {
  const [page, setPage] = useState(0);
  const panel = useRef(null);
  const start = page * friendsPerPage;
  const end = Math.min(start + friendsPerPage, friends.length);
  useEffect(() => {
    panel.current.scrollIntoView({ block: "nearest" });
  }, []);

  return (
    <div className="friend-ratings" ref={panel}>
      {friends.length > friendsPerPage && (
        <div className="friend-pages">
          <button
            aria-label="Previous friend ratings"
            disabled={start === 0}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeft />
          </button>
          <span aria-live="polite" aria-atomic="true">
            {start + 1 === end ? end : `${start + 1}–${end}`} of {friends.length}
          </span>
          <button
            aria-label="Next friend ratings"
            disabled={end === friends.length}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
      <ul aria-label="Friends’ ratings">
        {friends.slice(start, end).map(({ name, stars }) => (
          <li key={name}>
            <span className="friend-initial" aria-hidden="true">
              {name[0].toUpperCase()}
            </span>
            <span className="friend-name">@{name}</span>
            <span className="stars-label" aria-label={stars.toFixed(1) + " out of 5 stars"}>
              <Star aria-hidden="true" />
              {stars.toFixed(1)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Scores({ p }) {
  const { profile, open } = useApp();
  const prediction = scoreFor(profile, p);
  const skipped = profile.excludedIds?.includes(p.id);
  const adjusted = profile.personal?.[p.id] != null;
  const basis = adjusted
    ? profile.estimates
      ? "Your quiz and ratings"
      : "Based on your ratings"
    : "Based on your quiz";
  const friends = Object.entries(profile.friends || {})
    .flatMap(([name, ratings]) => {
      const rating = ratings.find((r) => r.id === p.id);
      return rating ? [{ name, ...rating }] : [];
    })
    .sort((a, b) => Date.parse(b.date) - Date.parse(a.date));
  const count = friends.length;
  const average = count ? friends.reduce((sum, r) => sum + r.stars, 0) / count : 0;
  const [info, setInfo] = useState("");
  const toggle = (key) => setInfo(info === key ? "" : key);
  return (
    <div className="scores">
      <button
        className="score-line"
        data-watch={prediction ? "score_seen" : undefined}
        data-product={p.id}
        aria-expanded={prediction ? info === "quiz" : undefined}
        onClick={() => prediction ? toggle("quiz") : open(profile.resultsLocked || profile.needsEmail ? "account" : "quiz")}
      >
        <b>{prediction ? Math.round(20 * prediction) + "%" : <Sparkles />}</b>
        <span>
          <strong>Your match</strong>
          {skipped ? "Excluded from your picks" : prediction ? basis : profile.resultsLocked ? "See my matches" : "Take the quiz"}
        </span>
        <ChevronRight />
      </button>
      {info === "quiz" && prediction && (
        <div className="match-explanation">
          <p>
            {matchReason(profile, p) ||
              (adjusted ? "Your ratings help shape this estimate." : "Based on your quiz rankings.")}
            <span>
              Estimated {prediction.toFixed(1)} / 5
              {profile.estimates && " · Quiz model trained on simulated ratings"}
              {!p.mix && " · Experimental"}
            </span>
          </p>
          {adjusted && <SharedNotes p={p} />}
        </div>
      )}
      {count > 0 && (
        <button
          className="score-line social-score"
          aria-expanded={info === "friends"}
          onClick={() => toggle("friends")}
        >
          <b>{average.toFixed(1)}</b>
          <span>
            <strong>Friend score</strong>
            {count} {count === 1 ? "friend" : "friends"}
          </span>
          <ChevronRight />
        </button>
      )}
      {info === "friends" && count > 0 && <FriendRatings key={count} friends={friends} />}
    </div>
  );
}

function Shop({ p, variant, setSize }) {
  const { profile, update, busy } = useApp();
  return (
    <section className="shop">
      <Prices p={p} variant={variant} setSize={setSize} />
      {Object.hasOwn(profile.purchases || {}, p.id) && (
        <button
          className="plain"
          disabled={busy}
          onClick={() => update("purchase", { id: p.id, bought: false }, "Purchase record removed")}
        >
          Remove purchase record
        </button>
      )}
    </section>
  );
}

function Recommendation({ item, source, deal = item.deal, savings }) {
  const { open } = useApp();
  return (
    <button
      className="row recommendation"
      onClick={() => open("detail", item.id, null, deal?.size, { source, savings })}
    >
      <Art p={item} />
      <span className="identity">
        <strong>{item.name}</strong>
        {deal && <span className="descriptor">{money(deal.price)}</span>}
      </span>
      <ChevronRight />
    </button>
  );
}

function NoteGallery({ product }) {
  const title = useId();
  const gallery = useRef(null);
  const [scrollable, setScrollable] = useState(false);
  useLayoutEffect(() => {
    const el = gallery.current;
    const measure = () => setScrollable(el.scrollWidth > el.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [product]);

  return (
    <>
      <h3 id={title}>{product.scentLabel ? "Scent" : "Scent notes"}</h3>
      <div className="note-gallery" ref={gallery} role="group" aria-labelledby={title}
        tabIndex={scrollable ? 0 : undefined}>
        {product.notes.map((n) => (
          <div key={n}>
            <span>{notePhoto(n) ? <img loading="lazy" src={notePhoto(n)} alt="" /> : <Leaf />}</span>
            {n}
          </div>
        ))}
      </div>
    </>
  );
}

export function Detail({ p, section, initialSize, comparison, active }) {
  const { products, rated, open, profile } = useApp();
  const [size, setSize] = useState(initialSize);
  const variant = p.variants.find((v) => v.size === size) || p.deal;
  const shared = comparison ? p.notes.filter((n) => comparison.source.notes.includes(n)) : [];
  const { cheaper, similar } = useMemo(
    () => recommendations(products, p, variant, profile),
    [products, p, variant, profile],
  );
  const [panel, setPanel] = useState(section || null);
  const heading = useRef(null);
  const [compact, setCompact] = useState(false);
  const returnTo = useRef(null);

  function rememberRow(event) {
    const row = event.target.closest("button.row");
    if (row) {
      const dialog = row.closest("dialog");
      returnTo.current = { row, top: row.getBoundingClientRect().top, scroll: dialog.scrollTop };
    }
  }

  // Restore the row itself, so even a change in content above it (e.g. a new
  // rating adding shared notes) won't displace it when returning.
  useLayoutEffect(() => {
    if (!active) return;
    const dialog = heading.current.closest("dialog");
    const saved = returnTo.current;
    if (saved?.row.isConnected) {
      dialog.scrollTop += saved.row.getBoundingClientRect().top - saved.top;
      saved.row.focus({ preventScroll: true });
    } else {
      dialog.scrollTop = saved?.scroll ?? 0;
      if (dialog.open) dialog.querySelector(".modal-tools button")?.focus({ preventScroll: true });
    }
    returnTo.current = null;
  }, [active]);

  useEffect(() => {
    if (!active) return;
    const title = heading.current;
    const dialog = title.closest("dialog");
    const observer = new IntersectionObserver(
      ([entry]) => {
        setCompact(
          !entry.isIntersecting && entry.boundingClientRect.bottom <= dialog.getBoundingClientRect().top + 1,
        );
      },
      { root: dialog },
    );
    observer.observe(title);
    return () => observer.disconnect();
  }, [active]);
  const actions = useRef(null);
  const rating = useRef(null);
  const toggle = (name) => setPanel((current) => (current === name ? null : name));
  // Keep the selector visible above long price comparisons and when opening a shortcut.
  useEffect(() => {
    if (panel !== "shop" && !(section === "rate" && panel === "rate")) return;
    const frame = requestAnimationFrame(() => actions.current?.scrollIntoView({ block: "start" }));
    return () => cancelAnimationFrame(frame);
  }, [section, panel]);
  useEffect(() => {
    if (panel !== "rate") return;
    // Leave the trigger in place on tall screens. On a short screen reveal the save button.
    rating.current?.scrollIntoView({ block: "nearest" });
  }, [panel]);
  return (
    <div className="product-view" hidden={!active} onClickCapture={rememberRow}>
      {compact && (
        <div className="compact-heading">
          <div>
            {p.brand && (
              <a href={"#brand/" + encodeURIComponent(p.brand.toLowerCase())} onClick={() => open(null)}>
                {p.brand}
              </a>
            )}
            <button onClick={() => heading.current.closest("dialog").scrollTo(0, 0)} title="Back to product">
              {p.name}
            </button>
          </div>
        </div>
      )}
      <Art p={p} />
      <div className="detail-body">
        <div className="product-heading" ref={heading}>
          <div>
            {p.brand ? (
              <a
                className="brand-link"
                href={"#brand/" + encodeURIComponent(p.brand.toLowerCase())}
                onClick={() => open(null)}
              >
                {p.brand}
              </a>
            ) : (
              <small>{categories[p.category]}</small>
            )}
            <h2>{p.name}</h2>
          </div>
          <Save p={p} />
        </div>
        <p className="hint">
          {categories[p.category]} · <span className="capitalize">{p.family}</span>
          <ReviewLink p={p} />
        </p>
        {variant && (
          <button
            className="detail-price"
            aria-controls="price-panel"
            onClick={() => {
              if (panel === "shop") actions.current?.scrollIntoView({ block: "start" });
              else setPanel("shop");
            }}
          >
            <strong>{money(variant.price)}</strong>
            {variant.size && <span>· {variant.size}</span>}
            <ChevronRight aria-hidden="true" />
          </button>
        )}
        <Scores p={p} />
        <div ref={actions} className="product-actions">
          <Report p={p} expanded={panel === "report"} onExpand={(value) => setPanel(value ? "report" : null)}>
            <button
              aria-pressed={panel === "shop"}
              aria-controls="price-panel"
              onClick={() => toggle("shop")}
            >
              <ShoppingBag /> {shopLabel(variant)}
            </button>
            <button
              aria-pressed={panel === "rate"}
              aria-controls="rating-panel"
              onClick={() => toggle("rate")}
            >
              <Star fill={panel === "rate" ? "currentColor" : "none"} />
              {rated[p.id] ? "Edit rating" : "Rate"}
            </button>
          </Report>
        </div>
        <div ref={rating} id={active ? "rating-panel" : undefined} hidden={panel !== "rate"}>
          <Rating p={p} />
        </div>
        <div className={panel === "shop" ? "detail-sections prices-first" : "detail-sections"}>
          {p.notes.length > 0 && (
            <section className="scent-notes">
              <NoteGallery product={p} />
              {shared.length > 0 && (
                <p className="hint">
                  Shares {new Intl.ListFormat("en").format(shared.slice(0, 3))} with {comparison.source.name}.
                </p>
              )}
            </section>
          )}
          <div id={active ? "price-panel" : undefined} hidden={panel === "rate" || panel === "report"}>
            <Shop p={p} variant={variant} setSize={setSize} />
            {comparison?.savings && variant.size === initialSize && (
              <p className="hint">
                {money(comparison.savings)} less than {comparison.source.name} for {variant.size}.
              </p>
            )}
          </div>
        </div>
        {cheaper.length > 0 && (
          <section className="recommendations for-less">
            <h3>Similar scents for less</h3>
            <div className="recommendation-list">
              {cheaper.map(({ p: item, deal }) => (
                <Recommendation
                  key={item.id}
                  source={p}
                  item={item}
                  deal={deal}
                  savings={variant.price - deal.price}
                />
              ))}
            </div>
          </section>
        )}
        {similar.length > 0 && (
          <section className="recommendations">
            <h3>You might also like</h3>
            <div className="recommendation-list">
              {similar.map((item) => (
                <Recommendation key={item.id} source={p} item={item} />
              ))}
            </div>
          </section>
        )}
        {p.tile >= 0 && <p className="hint">Product illustration. Packaging may vary.</p>}
      </div>
    </div>
  );
}

export function Row({ p, sub, stars, rank, onSelect, saved }) {
  const { open } = useApp();
  return (
    <button className="row" onClick={onSelect || (() => open("detail", p.id))}>
      {rank && <b className="rank">{rank}</b>}
      <Art p={p} />
      <span className="identity">
        <strong>{p.name}</strong>
        <span className="descriptor">{[p.brand, sub].filter(Boolean).join(" · ")}</span>
      </span>
      {stars && (
        <span className="stars-label">
          <Star />
          {stars.toFixed(1)}
        </span>
      )}
      {saved && !stars && <Bookmark className="log-saved" aria-label="Saved" />}
      <ChevronRight />
    </button>
  );
}

function PredictionResult({ result, done, again }) {
  const { prediction, stars } = result;
  return (
    <div className="prediction-result">
      <div role="status">
        <h3>
          <Check /> Rating saved
        </h3>
        <dl>
          <div>
            <dt>Scentbook predicted</dt>
            <dd>
              {prediction.toFixed(1)} <Star aria-hidden="true" />
            </dd>
          </div>
          <div>
            <dt>You rated</dt>
            <dd>
              {stars.toFixed(1)} <Star aria-hidden="true" />
            </dd>
          </div>
        </dl>
        <p className="hint">{percent(prediction)} before you rated this scent.</p>
      </div>
      <div className="actions">
        <button className="link" onClick={again}>
          Log another
        </button>
        <button autoFocus className="primary" onClick={done}>
          Done
        </button>
      </div>
    </div>
  );
}

export function Log({ active, onRated, failed }) {
  const { products, byId, rated, profile, busy, open } = useApp();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [limit, setLimit] = useState(20);
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [expanded, setExpanded] = useState(false);
  const resultsPane = useRef(null);
  const lastRow = useRef(null);
  const summary = useRef(null);
  const logScroll = useRef(null);
  useLayoutEffect(() => {
    if (!active || logScroll.current === null || !summary.current) return;
    summary.current.closest("dialog").scrollTop = logScroll.current;
    summary.current.focus({ preventScroll: true });
    logScroll.current = null;
  }, [active]);
  const results = useMemo(
    () => query.trim() || category !== "all"
      ? search(products, query, category)
      : suggestedScents(products, byId, rated),
    [products, byId, query, category, rated],
  );
  useEmptySearch(query, category, active && !selected && products.length > 0 && !results.length);

  function backToResults() {
    setSelected(null);
    setResult(null);
    requestAnimationFrame(() => {
      const row = lastRow.current?.isConnected ? lastRow.current : resultsPane.current?.querySelector(".row");
      row?.focus({ preventScroll: true });
    });
  }

  function filter(text, group) {
    setQuery(text);
    setCategory(group);
    setLimit(20);
    resultsPane.current.scrollTop = 0;
  }

  return (
    <>
      {/* Keep rows still when focus moves from the search box to a result. */}
      <div
        className="log-picker"
        hidden={!!selected}
        data-expanded={expanded}
        onFocusCapture={(e) => {
          if (e.target.type === "search") setExpanded(true);
        }}
      >
        <h2>Log a scent</h2>
        <SearchBox value={query} onChange={(value) => filter(value, category)} focus />
        <div className="log-filters">
          <strong aria-live="polite">
            {query.trim() || category !== "all"
              ? results.length + (results.length === 1 ? " result" : " results")
              : "Suggested scents"}
          </strong>
          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => filter(query, e.target.value)}
          >
            {Object.entries(categories).map(([key, name]) => (
              <option key={key} value={key}>
                {key === "all" ? "All categories" : name}
              </option>
            ))}
          </select>
        </div>
        <div className="log-results" ref={resultsPane}>
          {results.slice(0, limit).map((p) => (
            <Row
              key={p.id}
              p={p}
              sub={categories[p.category]}
              stars={rated[p.id]?.stars}
              saved={profile.saved.includes(p.id)}
              onSelect={(e) => {
                lastRow.current = e.currentTarget;
                setSelected(p);
              }}
            />
          ))}
          {results.length > limit && (
            <button className="chip more" onClick={() => setLimit(limit + 20)}>
              Show more <Plus />
            </button>
          )}
          {failed ? (
            <p>
              Couldn’t load the catalog.{" "}
              <button className="link" onClick={() => location.reload()}>
                Retry
              </button>
            </p>
          ) : !products.length ? (
            <p role="status">Loading scents…</p>
          ) : (
            !results.length && (
              <div className="log-empty">
                <h3>No scents found</h3>
                <p>Try a different brand, product or note.</p>
                <button className="chip" onClick={() => filter("", "all")}>
                  Clear filters
                </button>
              </div>
            )
          )}
        </div>
      </div>
      {selected && (
        <div className="log-product" hidden={!active}>
          <button className="plain" autoFocus disabled={busy} onClick={backToResults}>
            <ArrowLeft /> Back to results
          </button>
          <button
            ref={summary}
            type="button"
            className="log-summary"
            disabled={busy}
            aria-label={`View ${selected.brand || ""} ${selected.name} details`}
            onClick={(event) => {
              logScroll.current = event.currentTarget.closest("dialog").scrollTop;
              open("detail", selected.id);
            }}
          >
            <Art p={selected} />
            <Name p={selected} />
            <ChevronRight aria-hidden="true" />
          </button>
          {result && rated[selected.id]?.stars === result.stars ? (
            <PredictionResult
              result={result}
              done={() => onRated(result.stars)}
              again={() => {
                filter("", category);
                backToResults();
              }}
            />
          ) : (
            <>
              <Rating
                key={rated[selected.id]?.stars ?? "new"}
                p={selected}
                onRated={(stars, prediction) => {
                  if (prediction != null) setResult({ prediction, stars });
                  else onRated(stars);
                }}
              />
              <Save p={selected} full />
              <Report p={selected} />
            </>
          )}
        </div>
      )}
    </>
  );
}
