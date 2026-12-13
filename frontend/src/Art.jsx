import { useState } from "react";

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

export const notes = {
  bergamot: 8,
  jasmine: 13,
  lavender: 1,
  musk: 0,
  powdery: 0,
  sandalwood: 10,
  cedar: 10,
  mint: 4,
  "fresh spicy": 4,
  fresh: 0,
  floral: 1,
  leather: 2,
  coconut: 3,
  green: 4,
  aromatic: 4,
  smoky: 6,
  sweet: 7,
  citrus: 8,
  rose: 9,
  woody: 10,
  vanilla: 11,
  marine: 12,
  aquatic: 12,
  "white floral": 13,
  herbal: 14,
  fruity: 15,
  cherry: 15,
};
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
  const [missing, setMissing] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const tone = p.tile >= 0 ? colors[p.tile] : colors[parseInt(p.id.slice(-2), 36) % colors.length];
  const bg = p.category === "lotion" ? "#f8ce8d" : p.category === "oil" ? "#f6b8ae" : tone;
  const note = notes[p.notes[0]] ?? notes[p.family];
  return (
    <span className={"art " + p.category} style={{ backgroundColor: bg }}>
      {p.tile >= 0 ? (
        <Tile product index={p.tile} />
      ) : (
        <>
          {!missing && p.id !== "B005OTXMWU" && (
            <img
              alt=""
              referrerPolicy="no-referrer"
              loading="lazy"
              className={(p.image ? "brand-image" : "listing-image") + (loaded ? " ready" : "")}
              src={
                p.image ||
                (p.photo
                  ? "https://m.media-amazon.com/images/I/" + p.photo
                  : "https://images-na.ssl-images-amazon.com/images/P/" + p.id + ".01.LZZZZZZZ.jpg")
              }
              onLoad={(e) => (e.target.naturalWidth < 20 ? setMissing(true) : setLoaded(true))}
              onError={() => setMissing(true)}
            />
          )}
          {(!loaded || missing) && <Tile index={note} />}
        </>
      )}
    </span>
  );
}
