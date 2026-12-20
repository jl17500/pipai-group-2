"""Audit the catalog's variant labels. Use --write to save a clean report's changes."""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import re

CATALOG = Path(__file__).resolve().parents[2] / "catalog"
FORMATS = {"roll-on": "Roll-On", "dab-on": "Dab-On", "spray": "Spray"}
UNITS = {"floz": "fl oz", "ml": "ml", "oz": "oz", "bar": "bar", "g": "g",
         "liter": "liter", "gallon": "gallon"}


def normalize(raw, form=None):
    """Return the display key and optional format. Never infer volume from weight."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("missing size label")
    value = " ".join(raw.lower().split())
    if form:
        form = FORMATS.get(str(form).lower())
        if not form:
            raise ValueError("unknown format")
    if value == "standard":
        return form or "", form
    if value == "gallon":
        value = "1 gallon"
    match = re.fullmatch(r"(roll-on|dab-on|spray)(?:\s+(?:·\s*)?(.+))?", value)
    if match:
        if form and form != FORMATS[match[1]]:
            raise ValueError("conflicting formats")
        form = FORMATS[match[1]]
        if not match[2]:
            return form, form
        value = match[2]
    value = re.sub(r"^refill \((.+)\)$", r"\1 refill", value)
    match = re.fullmatch(r"(\d*\.?\d+)\s*(fl\.?\s*oz\.?|oz\.?|ml|g|bar|liter|gallon)(?: (refill|duo))?", value)
    if not match:
        raise ValueError("unknown unit, format or pack description")
    quantity = Decimal(match[1])
    if quantity <= 0:
        raise ValueError("nonpositive quantity")
    unit = UNITS[re.sub(r"[. ]", "", match[2])]
    label = f"{quantity.normalize():f} {unit}"
    if match[3]:
        label += " " + match[3].title()
    return (f"{form} · {label}" if form else label), form


def records(value, path=""):
    if isinstance(value, dict):
        if "size" in value or "rawSize" in value:
            yield path, value
        for key, child in value.items():
            yield from records(child, f"{path}/{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from records(child, f"{path}/{i}")


def audit(directory, write=False):
    before, after = Counter(), Counter()
    issues, changes = [], {}
    for file in sorted(directory.rglob("*.json")):
        data = json.loads(file.read_text(encoding="utf8"))
        seen = set()
        for key, row in records(data):
            raw = row.get("rawSize", row.get("size"))
            before[str(raw)] += 1
            try:
                label, form = normalize(raw, row.get("format"))
            except ValueError as error:
                issues.append(f"{file.name}{key}: {raw!r} ({error})")
                continue
            after[label] += 1
            # Merging two listings for one store would corrupt price comparisons.
            identity = (key.rsplit("/", 1)[0], row.get("store"), label)
            if row.get("store") and identity in seen:
                issues.append(f"{file.name}{key}: duplicate store and variant {label!r}")
            seen.add(identity)
            updated = {"rawSize": raw, **row, "size": label}
            if form:
                updated["format"] = form
            if row != updated:
                row.clear()
                row.update(updated)
                changes[file] = data
    for title, counts in (("Before (raw)", before), ("After (display)", after)):
        print(f"{title} — {counts.total()} entries, {len(counts)} distinct labels")
        for label, n in sorted(counts.items()):
            print(f"  {n:3}  {label or '(hidden)'}")
    print(f"Unparsed: {before.total() - after.total()}")
    for issue in issues:
        print(issue)
    if issues:
        return 1
    if write:
        for file, data in changes.items():
            tmp = file.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
            tmp.replace(file)
    print(f"Files {'written' if write else 'needing normalization'}: {len(changes)}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    raise SystemExit(audit(CATALOG, parser.parse_args().write))
