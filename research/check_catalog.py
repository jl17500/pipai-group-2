"""Inspect Duet's Step 5 snapshot offline and make a blinded, eight-category audit."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
from zipfile import ZipFile

from step1_products import CATEGORIES, ROOT, read_jsonl


def cell(value):
    s = str(value or "")
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("handoff", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "catalog-check")
    args = ap.parse_args()
    with ZipFile(args.handoff) as z:
        member, = [n for n in z.namelist() if n.endswith("data/processed/step5/products.jsonl")]
        with z.open(member) as f:
            rows = list(read_jsonl(f))
    if len({p["id"] for p in rows}) != len(rows):
        raise ValueError("Duplicate product IDs in Step 5")
    old = {p["id"]: p for p in rows if p["source"] == "care_json"}
    care = json.loads((ROOT / "catalog" / "care.json").read_text(encoding="utf8"))
    amazon = [p for p in rows if p["source"] == "amazon_2023_beauty"]
    by_cat = defaultdict(list)
    parents = Counter(p["parent_asin"] for p in amazon)
    args.out.mkdir(parents=True)
    with (args.out / "catalog-flags.csv").open("x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "parent", "category", "title", "checks"])
        for p in amazon:
            by_cat[p["category"]].append(p)
            flags = []
            mass = sum(p["shares"].values())
            if not p["is_unscented"] and mass == 0:
                flags.append("missing family")
            elif abs(mass - int(not p["is_unscented"])) > 1e-6:
                flags.append("check normalization")
            if parents[p["parent_asin"]] > 1:
                flags.append("verify variant and parent count")
            if p["label_confidence"] == "low":
                flags.append("low confidence")
            if flags:
                w.writerow(map(cell, [p["id"], p["parent_asin"], p["category"], p["name"], " | ".join(flags)]))
    with (args.out / "blind-review.csv").open("x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "brand", "title", "listing", "variant_correct", "is_unscented",
                    "primary_family", "strength", "source_url", "notes"])
        rng = random.Random(2026)
        used = set()
        for cat in CATEGORIES:
            pool = sorted(by_cat[cat], key=lambda p: p["id"])
            rng.shuffle(pool)
            n = 0
            for p in pool:
                if p["parent_asin"] in used:
                    continue
                used.add(p["parent_asin"])
                link = "https://www.amazon.com/dp/" + (p["asin"] or p["parent_asin"])
                w.writerow(map(cell, [p["id"], cat, p["brand"], p["name"], link] + [""]*6))
                n += 1
                if n == 8:
                    break
            if n != 8:
                raise ValueError("Too few distinct parents for " + cat)
    print("Care IDs missing from handoff:", sum(p["id"] not in old for p in care))
    print("Different notes:", sum(p["notes"] != old[p["id"]]["notes"] for p in care if p["id"] in old))
    print("Amazon records, parents, with scent aggregate:", len(amazon), len(parents),
          sum(p["scent_rating"] is not None for p in amazon))


if __name__ == "__main__":
    main()
