import { useId, useState } from "react";
import {
  ChartNoAxesCombined,
  ChevronDown,
  MoveRight,
  TrendingDown,
  TrendingUp,
  ExternalLink,
  Search,
} from "lucide-react";
import { categories } from "./catalog";

import { money, priceHistory, priceScale, priceWindow, sizeOptions } from "./pricing";
const shortDate = (value) =>
  new Date(value + "T12:00:00Z").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });

function Trend({ offers, size }) {
  const [days, setDays] = useState(0);
  const history = priceHistory(offers);
  if (!history) return null;
  const { start, end, points } = priceWindow(history, days);
  const crossYear = start.slice(0, 4) !== end.slice(0, 4);
  const dateLabel = (value) => shortDate(value) + (crossYear ? ", " + value.slice(0, 4) : "");
  return (
    <details
      className="trend"
      onToggle={({ currentTarget }) => {
        if (currentTarget.open) currentTarget.scrollIntoView({ block: "nearest" });
      }}
    >
      <summary>
        <ChartNoAxesCombined /> Price history <ChevronDown />
      </summary>
      <div className="chart">
        <PriceChart key={size + days} size={size} points={points} dateLabel={dateLabel} />
        <div className="price-windows" role="group" aria-label="Price history window">
          {[7, 30, 90, 0].map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={days === value}
              aria-label={value ? value + " days" : "All dates"}
              onClick={() => setDays(value)}
            >
              {value ? value + "D" : "All"}
            </button>
          ))}
        </div>
        {days > 0 && (
          <div className="window-caption" aria-live="polite">
            {dateLabel(start)} – {dateLabel(end)} · {points.length} {points.length === 1 ? "price" : "prices"}
          </div>
        )}
      </div>
    </details>
  );
}

function PriceChart({ size, points, dateLabel }) {
  const [selected, setSelected] = useState(points.length - 1);
  const gradient = useId();
  const first = points[0];
  const last = points.at(-1);
  const [date, price] = points[selected];
  const difference = Math.round(price * 100) - Math.round(first[1] * 100);
  const Icon = difference < 0 ? TrendingDown : difference > 0 ? TrendingUp : MoveRight;
  const change = !selected
    ? "Start price"
    : difference === 0
      ? "No change"
      : (difference < 0 ? "Down " : "Up ") + money(Math.abs(difference) / 100);
  const ticks = priceScale(points);
  const x = (value) =>
    first === last
      ? 0
      : (100 * (Date.parse(value) - Date.parse(first[0]))) / (Date.parse(last[0]) - Date.parse(first[0]));
  const y = (value) => (100 * (ticks[0] - value)) / (ticks[0] - ticks.at(-1));
  const path = points.map(([d, p]) => x(d) + "," + y(p)).join(" ");
  const markers =
    points.length <= 8 ? points.map((_, i) => i) : [...new Set([0, selected, points.length - 1])];
  // Snap to an actual observation, including when the dates are unevenly spaced.
  function inspect(event) {
    const bounds = event.currentTarget.parentElement.getBoundingClientRect();
    const at = (100 * (event.clientX - bounds.left)) / bounds.width;
    const next = points.findIndex(([d], i) => i > 0 && at < (x(points[i - 1][0]) + x(d)) / 2);
    setSelected(next === -1 ? points.length - 1 : next - 1);
  }
  return (
    <div className={"price-series" + (difference < 0 ? " lower" : "")}>
      <div className="chart-head">
        <strong>{money(price)}</strong>
        <span title={"Since " + dateLabel(first[0])}>
          <Icon aria-hidden="true" />
          {change}
        </span>
      </div>
      <p>
        <time dateTime={date}>{dateLabel(date)}</time> · Lowest price for {size}
      </p>
      {points.length > 1 && (
        <div className="chart-plot">
          <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
            <defs>
              <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1" gradientUnits="objectBoundingBox">
                <stop stopColor="currentColor" stopOpacity=".21" />
                <stop offset="1" stopColor="currentColor" stopOpacity=".015" />
              </linearGradient>
            </defs>
            <polygon points={"0,100 " + path + " 100,100"} fill={"url(#" + gradient + ")"} />
            <polyline
              points={path}
              vectorEffect="non-scaling-stroke"
              stroke="currentColor"
              strokeWidth="3"
              fill="none"
              strokeLinejoin="round"
            />
          </svg>
          {ticks.map((tick, i) => (
            <div key={tick} className="price-tick" style={{ top: i * 25 + "%" }}>
              <span>{money(tick)}</span>
            </div>
          ))}
          <div className="price-guide" style={{ left: x(date) + "%" }} />
          {markers.map((i) => (
            <span
              key={i}
              className={"price-point" + (selected === i ? " is-current" : "")}
              style={{ left: x(points[i][0]) + "%", top: y(points[i][1]) + "%" }}
            />
          ))}
          <input
            type="range"
            min="0"
            max={points.length - 1}
            value={selected}
            aria-label="Inspect historical prices"
            aria-valuetext={dateLabel(date) + " · " + money(price) + " · " + change}
            onChange={(e) => setSelected(Number(e.target.value))}
          />
          <div
            className="price-scrubber"
            aria-hidden="true"
            onPointerDown={(event) => {
              event.preventDefault();
              event.currentTarget.setPointerCapture(event.pointerId);
              inspect(event);
            }}
            onPointerMove={(event) => {
              if (event.currentTarget.hasPointerCapture(event.pointerId)) inspect(event);
            }}
          />
          <div className="price-dates">
            {[first, last].map(([d]) => (
              <time key={d} dateTime={d}>
                {dateLabel(d)}
              </time>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function Prices({ p, variant, setSize }) {
  const sizes = sizeOptions(p.variants);
  const size = variant?.size;
  const rows = variant?.rows || [];
  const lowest = rows[0]?.price;
  const cheapest = rows.length > 1 && lowest < rows[1].price;
  const q = encodeURIComponent([p.brand, p.name, categories[p.category], size].filter(Boolean).join(" "));
  return (
    <>
      <h3 className="compare-title">
        {variant?.stores > 1 ? "Compare prices" : "Where to buy"}{" "}
        {variant?.stores > 1 && <span>{variant.stores} stores</span>}
      </h3>
      {sizes.length > 0 && (
        <div className="size-pills" role="group" aria-label="Choose size">
          {sizes.map((value) => (
            <button className="chip" key={value} aria-pressed={value === size} onClick={() => setSize(value)}>
              {value}
            </button>
          ))}
        </div>
      )}
      <div className="stores">
        {rows.map((o, i) => (
          <a className="store-line" key={o.url} href={o.url} target="_blank" rel="noopener noreferrer">
            <span className="store-logo">
              {o.icon ? <img src={"/stores/" + o.icon} alt="" /> : o.store[0]}
            </span>
            <span className="store-name">
              {o.store}
              {i === 0 && cheapest && <strong>Lowest price</strong>}
            </span>
            <span className="store-value">
              {money(o.price)}
              {o.listPrice > o.price && (
                <span>
                  <s>{money(o.listPrice)}</s> <b>−{Math.round(100 * (1 - o.price / o.listPrice))}%</b>
                </span>
              )}
            </span>
            <ExternalLink />
          </a>
        ))}
        {!rows.length && (
          <a
            className="store-line"
            target="_blank"
            rel="noopener noreferrer"
            href={p.url || "https://www.amazon.com/dp/" + p.id}
          >
            <span className="store-logo">{p.url ? p.brand[0] : <img src="/stores/amazon.ico" alt="" />}</span>
            <span className="store-name">{p.url ? p.brand : "Amazon"}</span>
            <span className="hint">View listing</span>
            <ExternalLink />
          </a>
        )}
      </div>
      {rows.length > 0 && (
        <p className="hint">
          USD · {shortDate(rows[0].date)}, {rows[0].date.slice(0, 4)} · Before tax and shipping
        </p>
      )}
      {rows.length < 2 && (
        <a
          className="shop-search plain"
          target="_blank"
          rel="noopener noreferrer"
          href={"https://www.google.com/search?tbm=shop&q=" + q}
        >
          <Search />
          Compare on Google Shopping <ExternalLink />
        </a>
      )}
      <Trend size={size} offers={rows} />
    </>
  );
}
