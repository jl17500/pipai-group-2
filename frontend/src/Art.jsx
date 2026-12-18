import { ImageOff } from "lucide-react";
import { useState } from "react";
import { photoSources, productTint } from "./productArt.js";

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

export function Art({ p }) {
  return (
    <span className={"art " + p.category} style={{ backgroundColor: productTint(p) }}>
      {p.tile >= 0 ? <Tile product index={p.tile} /> : <ProductPhoto key={p.id} p={p} />}
    </span>
  );
}

function ProductPhoto({ p }) {
  const cutout = cutouts[`./cutouts/${p.id}.webp`];
  const sources = photoSources(p, cutout);
  const [index, setIndex] = useState(0);
  const [loaded, setLoaded] = useState(null);
  const src = sources[index];
  const kind = src === cutout ? "cutout" : p.image && !p.amazonParent ? "brand-image" : "listing-image";
  const failed = () => setIndex(index + 1);
  if (!src) {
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
      key={src}
      alt=""
      referrerPolicy="no-referrer"
      loading="lazy"
      className={loaded === src ? kind + " ready" : kind}
      src={src}
      onLoad={({ currentTarget: img }) => {
        if (Math.min(img.naturalWidth, img.naturalHeight) < 20) failed();
        else setLoaded(src);
      }}
      onError={failed}
    />
  );
}
