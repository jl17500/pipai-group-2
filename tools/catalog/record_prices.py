"""Add a new dated USD snapshot from a verified, full store offer CSV. Run before rebuilding."""
import argparse
import csv
from datetime import date
from decimal import Decimal
import json
import re
from urllib.parse import unquote, urlsplit
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def validate_identity(category, offer):
    """Reject obvious cross-format imports before publishing any observations."""
    path = unquote(urlsplit(offer["url"]).path).lower()
    if category == "candle" and (
        re.search(r"(?:ml|fl\.?\s*oz)\b", offer["size"], re.I)
        or re.search(r"\b(?:cologne|parfum|toilette|perfume|body-mist|p417179)\b", path)
    ):
        raise ValueError(f"Candle cannot use a liquid fragrance offer: {path}")


def amount(value):
    money = Decimal(value)
    if not money.is_finite() or money <= 0 or money > 100000 or money.quantize(Decimal("0.01")) != money:
        raise ValueError("Expected a positive USD price with at most two decimals.")
    return float(money)


def merge(offers, rows, day):
    latest = date.fromisoformat(day)
    lookup = {(pid, o["url"]): o for pid, group in offers.items() for o in group}
    for row in rows:
        offer = lookup.pop((row["product_id"], row["url"]))
        # Existing CSVs can still contain the retailer's original size label.
        sizes = (offer["size"], offer.get("rawSize", offer["size"]))
        if row["store"] != offer["store"] or row["size"] not in sizes:
            raise ValueError("Size or retailer changed. Review the variant first.")
        if latest <= date.fromisoformat(offer["date"]):
            raise ValueError("Supply a later observation date.")
        price = amount(row["price"])
        offer.setdefault("history", []).append([offer["date"], offer["price"]])
        offer.update(price=price, date=day)
        offer.pop("listPrice", None)
        if row["listPrice"] and amount(row["listPrice"]) > price:
            offer["listPrice"] = amount(row["listPrice"])
    if lookup:
        raise ValueError("Missing offers. Supply a complete snapshot of the tracked variants.")
    return offers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("date", help="Observation date in YYYY-MM-DD form")
    args = parser.parse_args()
    path = ROOT / "catalog" / "offers.json"
    with args.csv_file.open(encoding="utf-8-sig", newline="") as f:
        data = merge(json.loads(path.read_text()), csv.DictReader(f), args.date)
    from backend.library_api import CATEGORIES
    for pid, offers in data.items():
        for offer in offers:
            validate_identity(CATEGORIES[pid], offer)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)
