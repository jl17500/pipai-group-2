"""Generate independent review files under frontend/dist/studio after npm run build."""
import csv
from collections import Counter
from html import escape
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from backend.library_api import CATALOG

OUT = ROOT / "frontend/dist/studio"
OUT.mkdir(exist_ok=True)
with (ROOT / "catalog" / "care_sources.csv").open(encoding="utf8") as source:
    sources = {r["product_id"]: r for r in csv.DictReader(source)}
IMAGES = Counter(r.get("photo") or r.get("image") for r in CATALOG)
fields = "product_id,brand_or_store,product_name,category,scent_family,notes,source_url,image_url,review_flags,review_status,replacement_url,review_note".split(",")
rows = []
for r in CATALOG:
    uid = r["id"]
    photo = r.get("image") or r["photo"]
    link = r.get("image") or "https://m.media-amazon.com/images/I/" + photo
    brand = r.get("brand") or r.get("store") or ""
    flags = []
    if uid == "B005OTXMWU":
        flags.append("wrong image")
    image_status = sources.get(uid, {}).get("image_status")
    reviewed = image_status in {"reviewed main photo", "reviewed alternate photo"}
    if image_status == "check by eye":
        flags.append("check by eye")
    if IMAGES[photo] > 1:
        flags.append("shared URL")
    if not brand:
        flags.append("missing store")
    status = "Verified" if reviewed else "Pending"
    rows.append([uid, brand, r["name"], r["category"], r["family"], "; ".join(r["notes"]),
                 r.get("url") or "https://www.amazon.com/dp/" + uid, link, "; ".join(flags),
                 "Wrong photo" if uid == "B005OTXMWU" else status, "",
                 "Tote bag shown instead of candle" if uid == "B005OTXMWU" else ""])
rows.sort(key=lambda r: (r[0] != "B005OTXMWU", "shared URL" not in r[8], not r[8], r[3], r[1], r[2]))
assert len(rows) == len({r[0] for r in rows})
assert all(row[7].startswith("https://") for row in rows)


def write_csv(name, data):
    with (OUT / name).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL)
        for row in data:
            writer.writerow(["'" + v if re.match(r"^\s*[-@+=]",v) else v for v in map(str,row)])


def page(name, body, title):
    (OUT / name).write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        + "<title>Scentbook · " + title + "</title><style>" + (HERE/"studio.css").read_text() + "</style><body><main>"
        + '<header><div class="logo">' + (ROOT/"frontend/public/scentbook.svg").read_text() + 'Scentbook</div><small>' + title + "</small></header>"
        + body + "</main></body></html>", encoding="utf8")


write_csv("photos.csv", [fields] + rows)
page("photos.html", (HERE/"photos.html").read_text().replace("/*DATA*/", json.dumps(rows).replace("<", r"\u003c")).replace("/*FIELDS*/",json.dumps(fields)), "Photo review")
families = ("fresh", "floral", "woody", "sweet")
counts = Counter((p["category"],p["family"]) for p in CATALOG)
targets = []
for cat in sorted({p["category"] for p in CATALOG}):
    n = [counts[cat, family] for family in families]
    targets.append([cat, sum(n), *n, *(max(0, 5-v) for v in n), sum(max(0, 5-v) for v in n)])
assert sum(row[1] for row in targets) == len(CATALOG)
write_csv("coverage.csv", [["category","total", *families, *("need_"+f for f in families), "need_total"]] + targets)
# Preserve the original intake cohort so a rebuild never replaces completed
# research with a new blank template when a coverage goal is reached.
care = sorted((p for p in CATALOG if "mix" not in p), key=lambda p: (p["category"], p["brand"], p["name"]))
assert {p["id"] for p in care} == set(sources)
fields = ["product_id", "category", "brand", "name", "family", "notes", "image", "average", "reviewCount"]
metadata = [k for k in next(iter(sources.values())) if k != "product_id"]


def product_row(p):
    src = sources[p["id"]]
    data = {**p, "product_id": p["id"], "notes": "; ".join(p["notes"])}
    return [data.get(k, "") for k in fields] + [src[k] for k in metadata]


header = fields + metadata
for name, batch in (("care-audit", "original"), ("new-products", "new"), ("care-catalog", None)):
    write_csv(name + ".csv", [header] + [
        product_row(p) for p in care if not batch or sources[p["id"]]["batch"] == batch
    ])

# The collection brief specified counts in fresh, floral, woody, sweet order.
slots = [["slot", *header]]
for category, needs in {"shampoo": [1,3,4,2], "wash": [1,3,4,2],
                        "lotion": [2,4,3,0], "oil": [3,1,1,2]}.items():
    for family, need in zip(families, needs):
        candidates = [p for p in care if p["category"] == category and p["family"] == family
                      and sources[p["id"]]["batch"] == "new"]
        candidates.sort(key=lambda p: (-len(p["notes"]), p["id"]))
        assert len(candidates) >= need, (category, family)
        for idx, p in enumerate(candidates[:need], 1):
            slots.append([f"{category}-{family}-{idx}", *product_row(p)])
write_csv("collection.csv", slots)
with ZipFile(OUT / "care-research.zip", "w", ZIP_DEFLATED) as archive:
    for filename in ["care-audit.csv", "new-products.csv", "care-catalog.csv", "collection.csv", "coverage.csv"]:
        archive.write(OUT / filename, filename)
    archive.write(ROOT / "docs" / "catalog-sources.md", "README.md")
(OUT / "model-plan.md").write_bytes((ROOT / "docs" / "model-plan.md").read_bytes())
offer_fields = ["store", "size", "url", "price", "listPrice", "date"]
write_csv("store-offers.csv", [["product_id", *offer_fields]] + [
    [p["id"], *(offer.get(field, "") for field in offer_fields)]
    for p in CATALOG for offer in p.get("offers", [])
])
ideas = []
picks = ["02","52","31","91","92"]
cards = ""
for line in (HERE/"ideas.md").read_text().splitlines():
    if line.startswith("## "):
        group = line.split(" / ")[-1]
    if re.match(r"^\d+\.", line):
        num, desc = line.split(". ",1)
        title, detail = desc.split(" — ",1)
        rank = str(list(picks).index(num)+1) if num in picks else ""
        ideas.append([num,group,title,detail,rank])
        cards += f'<article data-group="{escape(group)}" data-top="{rank}" id="idea{num}"><small>{num} · {escape(group)}</small><h3>{escape(title)}</h3><p>{escape(detail)}</p></article>'
assert [int(i[0]) for i in ideas] == list(range(1,101))
write_csv("ideas.csv", [["number","theme","idea","experiment","shortlist_rank"]] + ideas)
options = ''.join(f'<option>{escape(g)}</option>' for g in dict.fromkeys(i[1] for i in ideas))
page("ideas.html", (HERE/"ideas.html").read_text().replace("<!--CARDS-->",cards).replace("<!--GROUPS-->",options), "Product notebook")
for screen in ("detail", "lists", "rating", "prices", "friends", "recommendations"):
    filename = screen + ".jpg"
    (OUT / filename).write_bytes((ROOT / "docs" / "screens" / filename).read_bytes())
page("index.html", (HERE/"index.html").read_text(), "Project files")
with ZipFile(OUT/"photo-review.zip","w",ZIP_DEFLATED) as z:
    for f in ["photos.html","photos.csv"]:
        z.write(OUT/f,f)
print(len(rows),"rows,",sum(bool(r[8]) for r in rows),"flagged,",len(ideas),"ideas")
