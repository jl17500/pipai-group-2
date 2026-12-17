import { ImageOff } from "lucide-react";
import { useState } from "react";

// Only ship URLs in the JS bundle. The browser loads each photo as it approaches the viewport.
const cutouts = import.meta.glob("./cutouts/*.webp", {
  eager: true,
  query: "?no-inline",
  import: "default",
});

export function Tile({ index, product = false }) {
  const pos = (v) => (v * 100) / 3 + "%";
  return (
    <span
      aria-hidden
      className={product ? "tile pack" : "tile note"}
      style={{ backgroundPosition: pos(index % 4) + " " + pos(Math.floor(index / 4)) }}
    />
  );
}

// The light in .art fades into these deeper edge colors.
const colors = [
  "#cbb7ef",
  "#edbac8",
  "#efb3b9",
  "#abc9dc",
  "#c1d89d",
  "#9ed8d1",
  "#abc2ea",
  "#efd294",
  "#efa8b7",
  "#b5d5a9",
  "#fac592",
  "#d2b1e2",
  "#e9b4d1",
  "#cddaa4",
  "#f3afb0",
  "#d6c29b",
];

export function Art({ p }) {
  const tone = p.tile >= 0 ? colors[p.tile] : colors[parseInt(p.id.slice(-2), 36) % colors.length];
  const bg = p.category === "lotion" ? "#f8ce8d" : p.category === "oil" ? "#f6b8ae" : tone;
  return (
    <span className={"art " + p.category} style={{ backgroundColor: bg }}>
      {p.tile >= 0 ? <Tile product index={p.tile} /> : <ProductPhoto key={p.id} p={p} />}
    </span>
  );
}

function ProductPhoto({ p }) {
  const [useOriginal, setUseOriginal] = useState(false);
  const cutout = !useOriginal && cutouts[`./cutouts/${p.id}.webp`];
  const [status, setStatus] = useState(p.id === "B005OTXMWU" ? "missing" : "loading");
  const failed = () => {
    if (cutout) {
      setUseOriginal(true);
      setStatus("loading");
    } else {
      setStatus("missing");
    }
  };
  if (status === "missing") {
    return (
      <span
        className="missing-photo"
        role="img"
        aria-label={[p.brand, "No photo"].filter(Boolean).join(" · ")}
      >
        <ImageOff aria-hidden="true" />
        {p.brand && <strong>{p.brand}</strong>}
        <span>No photo</span>
      </span>
    );
  }
  return (
    <img
      key={cutout || "original"}
      alt=""
      referrerPolicy="no-referrer"
      loading="lazy"
      className={(cutout ? "cutout" : p.amazonParent ? "listing-image" : p.image ? "brand-image" : "listing-image") + (status === "ready" ? " ready" : "")}
      src={
        cutout ||
        p.image ||
        (p.photo
          ? "https://m.media-amazon.com/images/I/" + p.photo
          : "https://images-na.ssl-images-amazon.com/images/P/" + p.id + ".01.LZZZZZZZ.jpg")
      }
      onLoad={({ currentTarget: img }) =>
        Math.min(img.naturalWidth, img.naturalHeight) < 20 ? failed() : setStatus("ready")
      }
      onError={failed}
    />
  );
}
