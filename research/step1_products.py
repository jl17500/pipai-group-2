"""Local preflight. No network calls, model calls, or changes to the app catalog.

Use --handoff PATH with the original ZIP or --raw-dir PATH with downloaded
Amazon 2023 metadata and optional reviews. Writes to a new directory only.
"""
import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from category_rules import CATEGORIES, SMELL, SENT_SPLIT, SCENT_RE, SCENT_ALIAS, PA_RE, ASIN_RE, classify

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("Beauty_and_Personal_Care", "Health_and_Household")
MAX_PRODUCTS = 400
MAX_SENTENCES = 15


def read_jsonl(stream):
    for line in stream:
        if line.strip():
            yield json.loads(line)


def write_jsonl(path, rows):
    with path.open("x", encoding="utf8") as f:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=f)


def select(products):
    """One candidate per parent. Parent popularity cannot rank its children."""
    selected = {}
    for category in CATEGORIES:
        group = [p for p in products.values() if p["category"] == category]
        if not group:
            continue
        avg = sum(p["stars"] * p["count"] for p in group) / sum(p["count"] for p in group)
        group.sort(key=lambda p: (-p["count"], p["parent"]))
        popular = group[:350]
        eligible = [p for p in group[350:] if p["count"] >= 25 and p["stars"] >= 4.4]
        def score(p):
            return (p["count"] * p["stars"] + 50 * avg) / (p["count"] + 50)
        gems = sorted(eligible, key=lambda p: (-score(p), p["parent"]))[:50]
        for item in popular + gems:
            selected[item["parent"]] = dict(item, pick="popular" if item in popular else "hidden_gem",
                                            shrunk=round(score(item), 4))
    return selected


def from_handoff(path, legacy):
    # Reuse the cleaned selection. Never treat this subset as the full raw dataset.
    rows = {}
    inputs = defaultdict(dict)
    with ZipFile(path) as z:
        def member(name):
            matches = [p for p in z.namelist() if p.endswith("data/processed/" + name)]
            if len(matches) != 1:
                raise ValueError(f"Expected one copy of {name} in the supplied ZIP.")
            return z.open(matches[0])
        with member("step5/products.jsonl") as f:
            for p in read_jsonl(f):
                parent = p["parent_asin"]
                if p["source"] != "amazon_2023_beauty" or parent in legacy:
                    continue
                if parent not in rows:
                    rows[parent] = dict(parent=parent, category=p["category"], title=p["name"],
                                        brand=p["brand"], count=p["rating_count"], stars=p["avg_stars"],
                                        variants=[])
                rows[parent]["variants"].append(p["id"])
        selected = select(rows)
        parent_of = {v: pa for pa, row in selected.items() for v in row["variants"]}
        with member("step2/label_inputs.jsonl") as f:
            for p in read_jsonl(f):
                v = p["product_id"]
                if v not in parent_of:
                    continue
                pa = parent_of[v]
                # A parent can have several scent variants. Keep their sentences separate.
                inputs[pa][v] = list(dict.fromkeys(p["sentences"]))[:MAX_SENTENCES]
    return selected, inputs


def from_metadata(raw, legacy):
    rows = {}
    for category in SOURCES:
        with gzip.open(raw / f"meta_{category}.jsonl.gz", "rt", encoding="utf8") as f:
            for p in read_jsonl(f):
                pa = p.get("parent_asin")
                if not pa or pa in legacy:
                    continue
                title = p.get("title") or ""
                cat, _, _ = classify(p.get("categories") or [], title)
                count = int(p.get("rating_number") or 0)
                stars = float(p.get("average_rating") or 0)
                if not cat or count < 1 or not 1 <= stars <= 5:
                    continue
                if pa in rows and rows[pa]["count"] >= count:
                    continue
                rows[pa] = dict(parent=pa, category=cat, title=title, brand=p.get("store"),
                                count=count, stars=stars)
    selected = select(rows)
    # Second pass bounds memory for descriptions and images.
    for category in SOURCES:
        with gzip.open(raw / f"meta_{category}.jsonl.gz", "rt", encoding="utf8") as f:
            for line in f:
                m = PA_RE.search(line)
                if not m or m[1] not in selected:
                    continue
                p = json.loads(line)
                row = selected[m[1]]
                if row["title"] != p.get("title") or row["count"] != int(p.get("rating_number") or 0):
                    continue
                row.update(features=p.get("features"), description=p.get("description"),
                           images=(p.get("images") or [])[:1])
    return selected


def scan_reviews(raw, selected, legacy, out, cross):
    """Keep child identities. Disagreement is a flag, never a reason to auto-merge."""
    evidence = defaultdict(dict)
    counts = Counter()
    terms = defaultdict(Counter)
    users, other = defaultdict(set), set()
    seen_files = list(SOURCES) + (["All_Beauty", "Home_and_Kitchen"] if cross else [])
    for name in seen_files:
        with gzip.open(raw / (name + ".jsonl.gz"), "rt", encoding="utf8") as f:
            for line in f:
                m, child = PA_RE.search(line), ASIN_RE.search(line)
                if not m:
                    continue
                pa, asin = m[1], child[1] if child else m[1]
                is_legacy = pa in legacy or asin in legacy
                if not is_legacy and pa not in selected:
                    continue
                review = json.loads(line)
                user = review.get("user_id")
                if user and is_legacy:
                    other.add(user)
                if pa not in selected and pa not in legacy:
                    pa = asin
                counts[pa, asin] += 1
                text = (review.get("title") or "") + ". " + (review.get("text") or "")
                sentences = [s.strip()[:300] for s in SENT_SPLIT.split(text) if SMELL.search(s)]
                if not sentences:
                    continue
                words = {w.lower().replace("-", " ") for s in sentences for w in SCENT_RE.findall(s)}
                terms[pa, asin].update(sorted({SCENT_ALIAS.get(w, w) for w in words}))
                if is_legacy or pa not in selected:
                    continue
                if user:
                    users[user].add((pa, asin, review.get("timestamp")))
                bucket = evidence[pa].setdefault(asin, [])
                if len(bucket) < MAX_SENTENCES:
                    bucket.extend(s for s in sentences if s and s not in bucket)
                    del bucket[MAX_SENTENCES:]
    children = defaultdict(list)
    for (pa, child), n in sorted(counts.items()):
        counter = terms[pa, child]
        top, hits = next(iter(counter.most_common(1)), ("",0))
        signal = top if n >= 15 and hits >= 3 and hits > sum(counter.values()) / 2 else None
        children[pa].append(dict(child=child, reviews=n, dominant_keyword=signal))
    def flags():
        for pa, values in children.items():
            if len(values) < 2:
                continue
            labels = {v["dominant_keyword"] for v in values} - {None}
            yield dict(parent=pa, legacy=pa in legacy, possible_conflict=len(labels)>1, children=values)
    write_jsonl(out / "variant_checks.jsonl", flags())
    print("Review sources scanned:", ", ".join(seen_files))
    print("People with 2+ distinct smell reviews:", sum(len(v)>=2 for v in users.values()))
    print("Also reviewed a legacy listing (any star review):", len(users.keys() & other))
    print("No reviewer IDs saved. Missing files or legacy ASINs limit cross-category coverage.")
    return evidence


def run():
    ap = argparse.ArgumentParser(description=__doc__)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--handoff", type=Path)
    source.add_argument("--raw-dir", type=Path)
    ap.add_argument("--reviews", action="store_true", help="scan the local review files too")
    ap.add_argument("--crosscat", action="store_true", help="also scan All_Beauty and Home_and_Kitchen")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "preflight")
    args = ap.parse_args()
    if (args.reviews and not args.raw_dir) or (args.crosscat and not args.reviews):
        ap.error("--crosscat requires --reviews, and --reviews requires --raw-dir")
    if args.out.exists():
        ap.error("Choose a new --out folder. Existing results are preserved.")
    legacy = set(json.loads((ROOT / "catalog" / "listings.json").read_text(encoding="utf8")))
    if args.handoff:
        selected, inputs = from_handoff(args.handoff, legacy)
    else:
        selected = from_metadata(args.raw_dir, legacy)
        inputs = {}
    args.out.mkdir(parents=True)
    if args.reviews:
        inputs = scan_reviews(args.raw_dir, selected, legacy, args.out, args.crosscat)
    for pa,row in selected.items():
        groups = inputs.get(pa, {})
        # Round robin ensures no size/scent child silently monopolizes the parent.
        sample = []
        for i in range(MAX_SENTENCES):
            for child in sorted(groups):
                if i < len(groups[child]):
                    sample.append(dict(asin=child, sentence=groups[child][i]))
        row["evidence"] = sample[:MAX_SENTENCES]
    write_jsonl(args.out / "candidates.jsonl", selected.values())
    with (args.out / "counts.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["category","popular","hidden_gems","total_parents","with_review_text"])
        for cat in CATEGORIES:
            group = [p for p in selected.values() if p["category"] == cat]
            popular = sum(p["pick"]=="popular" for p in group)
            assert len(group) <= MAX_PRODUCTS
            row = [cat, popular, len(group)-popular, len(group), sum(bool(p["evidence"]) for p in group)]
            writer.writerow(row)
            print(*row)
    print("Stopped before labeling.",len(selected),"parent candidates.",args.out)


if __name__ == "__main__":
    run()
