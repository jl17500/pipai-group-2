import { track } from "./pilot";
import { ExternalLink, Search } from "lucide-react";
import { categories } from "./catalog";
import { money, sizeOptions } from "./pricing";
import PriceHistory, { shortDate } from "./PriceHistory";

export default function Prices({ p, variant, setSize }) {
  const sizes = sizeOptions(p.variants).filter(Boolean);
  const hasFormats = p.offers?.some((offer) => offer.format);
  const size = variant?.size;
  const rows = variant?.rows || [];
  const lowest = rows[0]?.price;
  const cheapest = rows.length > 1 && lowest < rows[1].price;
  const q = encodeURIComponent([p.brand, p.name, categories[p.category], size].filter(Boolean).join(" "));
  return (
    <>
      <h3
        className="compare-title"
        data-watch={variant?.stores > 1 ? "compare" : undefined}
        data-product={p.id}
        data-variant={size}
      >
        {variant?.stores > 1 ? "Compare prices" : "Where to buy"}{" "}
        {variant?.stores > 1 && <span>{variant.stores} stores</span>}
      </h3>
      {sizes.length > 0 && (
        <div className="size-pills" role="group" aria-label={hasFormats ? "Choose format" : "Choose size"}>
          {sizes.map((value) => (
            <button className="chip" key={value} aria-pressed={value === size} onClick={() => setSize(value)}>
              {value}
            </button>
          ))}
        </div>
      )}
      <div
        className="stores"
        onClick={(e) => {
          if (e.target.closest("a")) track("retailer", p.id);
        }}
      >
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
            <span className="store-logo">{p.url && !p.amazonParent ? p.brand[0] : <img src="/stores/amazon.ico" alt="" />}</span>
            <span className="store-name">{p.url && !p.amazonParent ? p.brand : "Amazon"}</span>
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
      {!rows.length && p.url && !p.amazonParent && (
        <a
          className="shop-search plain"
          onClick={() => track("retailer", p.id)}
          href={p.url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {p.brand || "Brand"} website <ExternalLink />
        </a>
      )}
      {rows.length < 2 && (
        <a
          className="shop-search plain"
          onClick={() => track("shopping_search", p.id)}
          target="_blank"
          rel="noopener noreferrer"
          href={"https://www.google.com/search?tbm=shop&q=" + q}
        >
          <Search />
          {rows.length ? "Compare on Google Shopping" : "Search Google Shopping"} <ExternalLink />
        </a>
      )}
      <PriceHistory size={size} offers={rows} />
    </>
  );
}
