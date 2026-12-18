import { useId, useState } from "react";
import {
  ChartNoAxesCombined,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { money, priceComparison, priceScale, priceTimeline } from "./pricing";

export const shortDate = (value) =>
  new Date(value + "T12:00:00Z").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });

const windows = [7, 30, 90, 0];
const colors = ["var(--sage)", "#33678b", "#ad5b1b"];

export default function PriceHistory({ offers, size }) {
  const [days, setDays] = useState(0);
  const timeline = priceTimeline(offers, days);
  if (!timeline) return null;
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
        <div className="price-windows" role="group" aria-label="Price history window">
          {windows.map((value) => (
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
        <PriceChart key={size + ":" + days} timeline={timeline} size={size} days={days} />
      </div>
    </details>
  );
}

function PriceChart({ timeline, size, days }) {
  const { dates, lines, points, start, end } = timeline;
  const [selected, setSelected] = useState(dates.length - 1);
  const [focus, setFocus] = useState(null);
  const visible = focus === null ? lines : [lines[focus]];
  const date = dates[selected];
  const quote = priceComparison(visible, selected);
  const firstIndex = focus === null ? 0 : visible[0].values.findIndex((v) => v !== null);
  const first = focus === null ? points[0][1] : visible[0].values[firstIndex];
  const delta = quote && (Math.round(quote.price * 100) - Math.round(first * 100)) / 100;
  const crossYear = start.slice(0, 4) !== end.slice(0, 4);
  const label = (d) => shortDate(d) + (crossYear ? ", " + d.slice(0, 4) : "");
  const dateText = shortDate(date) + ", " + date.slice(0, 4);
  const priceText = (v) => (v == null ? "—" : money(v));
  const allSame = lines.length === 1 && lines[0].stores.length > 1;
  const change = delta < 0 ? "Down " : "Up ";
  return (
    <div className="price-series">
      <div className="chart-head">
        <div>
          <span className="chart-label">
            {focus !== null
              ? visible[0].stores.join(" + ")
              : allSame
                ? "All " + lines[0].stores.length + " stores"
                : lines.length > 1
                  ? "Lowest price"
                  : lines[0].store}
            {" · "}
            {size}
          </span>
          <div className="chart-amount">
            <strong>{priceText(quote?.price)}</strong>
            {!!delta && (
              <span className={delta < 0 ? "fall" : "rise"}>
                {delta < 0 ? <TrendingDown /> : <TrendingUp />}
                {change}
                {money(Math.abs(delta))}
              </span>
            )}
          </div>
        </div>
        <div className="date-stepper">
          <button
            type="button"
            aria-label="Previous price date"
            disabled={!selected}
            onClick={() => setSelected(selected - 1)}
          >
            <ChevronLeft />
          </button>
          <time dateTime={date}>{label(date)}</time>
          <button
            type="button"
            aria-label="Next price date"
            disabled={selected === dates.length - 1}
            onClick={() => setSelected(selected + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      </div>
      <div className="price-context" aria-live="polite">
        {!quote ? (
          "No quote on this date"
        ) : delta ? (
          "Since " + label(dates[firstIndex])
        ) : quote.gap > 0 ? (
          <>
            <b>{money(quote.gap)} less</b> than {quote.next}
          </>
        ) : dates.length === 1 ? (
          "One recorded date in this period"
        ) : selected === firstIndex ? (
          "First recorded price in this period"
        ) : (
          "Same price as " + label(dates[firstIndex])
        )}
      </div>
      {dates.length > 1 && (
        <Plot
          dates={dates}
          lines={visible}
          selected={selected}
          select={setSelected}
          label={label}
          description={
            dateText +
            " · " +
            visible
              .map(
                (l) =>
                  l.stores.join(" and ") +
                  " " +
                  (l.values[selected] == null ? "no quote" : money(l.values[selected])),
              )
              .join(", ")
          }
        />
      )}
      {lines.length > 1 && (
        <div className="store-key" role="group" aria-label="Focus on a store">
          {lines.map((line, i) => (
            <button
              key={line.index}
              type="button"
              aria-pressed={focus === i}
              onClick={() => setFocus(focus === i ? null : i)}
              style={{ "--line": colors[line.index % colors.length] }}
            >
              <span className="key-symbol" aria-hidden="true" />
              <span>{line.stores.join(" + ")}</span>
              <b>{priceText(line.values[selected])}</b>
            </button>
          ))}
        </div>
      )}
      <div className="window-caption">
        {days ? label(start) + " – " + label(end) : crossYear ? "All dates" : end.slice(0, 4)}
        {" · "}
        {dates.length} {dates.length === 1 ? "day" : "days"} tracked
      </div>
    </div>
  );
}

function Plot({ dates, lines, selected, select, label, description }) {
  const gradient = useId();
  const prices = lines.flatMap((l) => l.values.filter((v) => v !== null));
  const ticks = priceScale(prices.map((v) => [null, v]));
  const first = Date.parse(dates[0]);
  const span = Date.parse(dates.at(-1)) - first;
  const xs = dates.map((d) => (100 * (Date.parse(d) - first)) / span);
  const y = (value) => (100 * (ticks[0] - value)) / (ticks[0] - ticks.at(-1));
  const mid = xs.findIndex((x) => x >= 40 && x <= 60);
  function inspect(event) {
    const bounds = event.currentTarget.parentElement.getBoundingClientRect();
    const at = (100 * (event.clientX - bounds.left)) / bounds.width;
    const next = xs.findIndex((x, i) => i > 0 && at < (xs[i - 1] + x) / 2);
    select(next === -1 ? dates.length - 1 : next - 1);
  }

  return (
    <div className={"chart-plot" + (prices.every((v) => v === prices[0]) ? " flat" : "")}>
      {ticks.map((tick, i) => (
        <div key={tick} className="price-tick" style={{ top: i * 25 + "%" }}>
          <span>{money(tick)}</span>
        </div>
      ))}
      <div className="price-guide" style={{ left: xs[selected] + "%" }} />
      {lines.map((line) => {
        const color = colors[line.index % colors.length];
        // Break paths at a missing offer instead of imputing another store's price.
        const segments = [[]];
        line.values.forEach((v, i) => {
          if (v === null) segments.push([]);
          else segments.at(-1).push(i);
        });
        return (
          <div key={line.index} style={{ color }}>
            <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">
              {lines.length === 1 && (
                <defs>
                  <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
                    <stop stopColor={color} stopOpacity=".19" />
                    <stop offset="1" stopColor={color} stopOpacity=".01" />
                  </linearGradient>
                </defs>
              )}
              {segments
                .filter((s) => s.length > 1)
                .map((s) => {
                  const path = s.map((i) => xs[i] + "," + y(line.values[i])).join(" ");
                  return (
                    <g key={s[0]}>
                      {lines.length === 1 && (
                        <polygon
                          points={xs[s[0]] + ",100 " + path + " " + xs[s.at(-1)] + ",100"}
                          fill={"url(#" + gradient + ")"}
                        />
                      )}
                      <polyline
                        points={path}
                        vectorEffect="non-scaling-stroke"
                        stroke={color}
                        strokeWidth="2.6"
                        fill="none"
                        strokeLinejoin="round"
                      />
                    </g>
                  );
                })}
            </svg>
            {segments
              .flatMap((s) =>
                s.filter((i) => dates.length <= 9 || i === selected || i === s[0] || i === s.at(-1)),
              )
              .map((i) => (
                <span
                  key={i}
                  className={"price-point" + (selected === i ? " is-current" : "")}
                  style={{ left: xs[i] + "%", top: y(line.values[i]) + "%" }}
                />
              ))}
          </div>
        );
      })}
      <input
        type="range"
        min="0"
        max={dates.length - 1}
        value={selected}
        aria-label="Inspect historical prices"
        aria-valuetext={description}
        onChange={(event) => select(Number(event.target.value))}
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
          if (event.pointerType === "mouse" || event.currentTarget.hasPointerCapture(event.pointerId))
            inspect(event);
        }}
      />
      <div className="price-dates">
        <time dateTime={dates[0]}>{label(dates[0])}</time>
        {mid > 0 && dates.length > 4 && label(dates[0]).length <= 7 && (
          <time dateTime={dates[mid]}>{label(dates[mid])}</time>
        )}
        <time dateTime={dates.at(-1)}>{label(dates.at(-1))}</time>
      </div>
    </div>
  );
}
