"""Experimental quiz interpretation. All weights are editorial, never probabilities."""
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from .personalization import ADDITIONS, LABELS
from .scent_profile import ACCORDS, ALIASES, PARENT, extract, normalize
from .survey_model import GRIDS, check_answers

# The private research export covers only the original perfume cohort.
# New fragrances always use their public catalog notes.
CATALOG_ONLY = {p["id"] for p in ADDITIONS if p["category"] == "perfume"}

# Possible mixed parent ASINs from research/resample.py. Keep the product in the
# catalog, but use no extra note evidence until the actual variant is resolved.
MIXED = frozenset("""
B000PH42H0 B078KHLY6K B07235RRDV B09MGNVRPD B0BB9GSVXS B0C2BY3XQV
B0BTH9CWGN B07S2T4PPJ B0B7R7XFMD B0C4763RSH
""".split())

# Separate a literal note from a weaker association. Never assign the whole
# sweet family to coconut, or assume a person who likes rain likes all citrus.
CUES = {
    "clean_linen": {"linen": 1, "clean": .75, "cotton": .6, "soapy": .45},
    "fresh_flowers": {"floral": .75, "white floral": .55, "yellow floral": .45},
    "leather": {"leather": 1, "smoky": .35},
    "coconut": {"coconut": 1, "tropical": .4, "lactonic": .25},
    "air_after_rain": {"rain": 1, "aquatic": .7, "ozonic": .65, "green": .25},
    "spring_garden": {"green": .7, "floral": .5, "grass": .65, "herbal": .3},
    "cabin_wood_fire": {"wood fire": 1, "smoky": .8, "woody": .5, "pine": .4},
    "bakery": {"gourmand": .75, "caramel": .8, "cinnamon": .6, "nutty": .45},
    "bergamot_lemon": {"bergamot": 1, "lemon": 1, "citrus": .7},
    "rose_peony": {"rose": 1, "peony": 1, "floral": .4},
    "cedar_sandalwood": {"cedar": 1, "sandalwood": 1, "woody": .55},
    "vanilla_tonka": {"vanilla": 1, "tonka": 1, "gourmand": .4},
}

# The fourth choice is automatically assigned. It is weak evidence of relative
# priority, not an explicit dislike. These weights don't modify predicted stars.
RANK_WEIGHT = (1., .4, -.15, -.35)


def quiz_profile(answers):
    check_answers(answers)
    return {o: RANK_WEIGHT[answers[f"{g}_{o}"] - 1] for g, options in GRIDS.items() for o in options}


def preferences(answers):
    """Inspectable signed preferences with the quiz choices supporting them."""
    signals = defaultdict(dict)
    for option, weight in quiz_profile(answers).items():
        for term, link in CUES[option].items():
            signals[term][option] = round(weight * link, 4)
    return {term: dict(relative=round(sum(parts.values()) / len(parts), 4), contributions=parts)
            for term, parts in signals.items()}


def canonical(label):
    term = normalize(label)
    return ALIASES.get(term, term)


def identity(name):
    # Preserve edition numbers. A token match for 'No 5' must not match 'No 19'.
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall("[a-z0-9]+", text))


def perfume_notes(rows, catalog):
    """Join only a unique full brand/name, target audience and ordered accord list."""
    wanted = defaultdict(list)
    for p in catalog:
        if p["category"] == "perfume" and p["id"] not in MIXED and p["id"] not in CATALOG_ONLY:
            wanted[identity(p["name"]), LABELS[p["id"]], tuple(p["notes"])].append(p["id"])
    matches = defaultdict(list)
    for row in rows:
        key = (identity(row["brand"] + " " + row["perfume"]), "for " + row["gender"],
               tuple(row["accords"].split(";")))
        if len(wanted.get(key, ())) == 1:
            matches[wanted[key][0]].append(row)
    result = {}
    for pid, candidates in matches.items():
        if len(candidates) != 1:
            continue
        row = candidates[0]
        # Full individual terms only. 'Lemon blossom' isn't necessarily lemon.
        layers = {}
        for layer in ("top", "middle", "base"):
            terms = {canonical(v) for v in row[layer + "_notes"].split(",")}
            known = sorted(terms.intersection(PARENT.keys() | ACCORDS))
            if known:
                layers[layer] = known
        if layers:
            result[pid] = layers
    return result


# Require a compatible catalog tag. The original tags may also be derived from
# titles, so this is a consistency check, not independent verification.
CANDLE_TAG = {
    "citrus": {"citrus"}, "floral": {"floral", "white floral"}, "woody": {"woody"},
    "aromatic": {"herbal"}, "warm spicy": {"spicy"}, "smoky": {"smoky"},
    "fruity": {"fruity", "tropical"}, "aquatic": {"aquatic"}, "sweet": {"gourmand", "nutty"},
    "fresh": {"clean"}, "earthy": {"earthy"}, "green": {"green"},
}
AMBIGUOUS = re.compile(r"\b(?:assorted|variety|sampler|bundle|scents|fragrances|collection|"
                       r"unscented|diffusers?|holders?|warmer|set|scent free|fragrance free|"
                       r"wax melts?|wickless|room spray|assortment|candles? and .+ candles?)\b")
MATERIALS = {"tea", "cotton", "bamboo", "honey", "orange", "water", "sand", "shea", "soap"}


def candle_notes(item):
    title = normalize(item["name"])
    if AMBIGUOUS.search(title):
        return []
    brand = normalize(item.get("store"))
    if brand:
        title = re.sub(r"\b" + re.escape(brand) + r"\b", " ", title)
    title = re.sub(r"\b(?:(?:coconut|bees|palm|soy) (?:wax|blend)|rose gold|cedar wick)\b", " ", title)
    accords = set().union(*(CANDLE_TAG.get(t, set()) for t in item["notes"]))
    return sorted(t for t in extract(title) - MATERIALS - set(item["notes"]) if PARENT.get(t) in accords)


def fingerprint(item, evidence, layers):
    """Keep declared notes, inferred accords and evidence sources distinct."""
    pid = item["id"]
    sources = {}
    if pid in MIXED or item.get("is_unscented"):
        return dict(category=item["category"], status="excluded", notes={}, accords={},
                    sources={}, layers={}, textures=[], intensity=None, freshness=None, sweetness=None)
    kind = evidence.get(pid, "catalog accord" if item["category"] == "perfume" else "catalog tag")
    sources[kind] = sorted({canonical(v) for v in item["notes"]})
    if item["category"] == "candle":
        extra = candle_notes(item)
        if extra:
            sources["candle title"] = extra
    if layers:
        sources["perfume pyramid"] = sorted(set().union(*layers.values()))
    notes, accords = {}, {}
    for source, terms in sources.items():
        reliability = {"candle title": .45, "perfume pyramid": .7, "catalog tag": .65,
                       "product name": .7, "variant name": .75, "scent name": .75}.get(source, .85)
        for term in terms:
            target = accords if term in ACCORDS else notes
            target[term] = max(target.get(term, 0), reliability)
            parent = PARENT.get(term)
            if parent:
                accords[parent] = max(accords.get(parent, 0), round(.55 * reliability, 4))
    # Positive descriptors only. A missing descriptor means unknown.
    return dict(category=item["category"], status="usable", notes=notes, accords=accords,
                sources=sources, layers=layers, intensity=None,
                textures=sorted(set(accords) & {"powdery", "lactonic", "creamy", "airy", "smoky"}),
                freshness=accords.get("fresh"), sweetness=accords.get("sweet"))


def build(catalog, perfume_csv=None):
    with Path(__file__).resolve().parents[1].joinpath("catalog", "care_sources.csv").open(encoding="utf8") as f:
        evidence = {r["product_id"]: r["evidence_type"] for r in csv.DictReader(f)}
    layers = {}
    if perfume_csv:
        with Path(perfume_csv).open(encoding="utf-8-sig") as f:
            layers = perfume_notes(csv.DictReader(f), catalog)
    return {p["id"]: fingerprint(p, evidence, layers.get(p["id"], {})) for p in catalog}


def cue_links(fp):
    """One vote per quiz choice. A lemon plus citrus tag cannot double-count."""
    terms = {**fp["accords"], **fp["notes"]}
    result = {}
    for option, cues in CUES.items():
        strength = max(terms.get(t, 0) * w for t, w in cues.items())
        if strength:
            result[option] = round(strength, 6)
    return result


def tie_scores(links, answers):
    signals = quiz_profile(answers)
    return {pid: round(sum(signals[k] * v for k, v in row.items()) / (1 + sum(row.values())), 6)
            for pid, row in links.items() if row}


def promotion_links(links, catalog):
    """Bundles may mix scents, and an odor to be removed isn't a scent note.

    This gate applies only to the lead and fourth picks, never to browsing
    or to the previous quiz tie-breaker.
    """
    result = {}
    for item in catalog:
        name = normalize(item["name"])
        if AMBIGUOUS.search(name) or re.search(r"\b(?:trio|odor eliminat\w*)\b", name):
            continue
        pid = item["id"]
        if links.get(pid):
            result[pid] = links[pid]
    return result


def favorite_evidence(links, answers):
    """Count each first choice once, even if several notes support it.

    A 0.40 floor admits direct title clues (0.45) but filters out weak
    associations such as inferring a love of coconut from a tropical accord.
    """
    favorites = {k for k, weight in quiz_profile(answers).items() if weight == 1}
    evidence = {}
    for pid, row in links.items():
        hits = [w for k, w in row.items() if k in favorites and w >= .40]
        if hits:
            evidence[pid] = (len(hits), round(sum(hits), 6))
    return evidence


def catalog_hash(catalog):
    fields = ("id", "category", "name", "notes", "store", "is_unscented")
    payload = [[p.get(k) for k in fields] for p in catalog]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


BUNDLE = Path(__file__).with_name("perfume_cues.json")


def perfume_signature(catalog):
    # Changes to prices, photos and unrelated care products need no rebuild.
    perfumes = sorted((p for p in catalog if p["category"] == "perfume" and p["id"] not in CATALOG_ONLY),
                      key=lambda p: p["id"])
    inputs = [catalog_hash(perfumes), [LABELS[p["id"]] for p in perfumes], CUES, sorted(MIXED)]
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


def perfume_bundle(catalog, enriched):
    """Keep just the additional numeric signals, without any raw note records."""
    updates = {}
    for item in catalog:
        pid = item["id"]
        if item["category"] != "perfume" or pid in MIXED or pid in CATALOG_ONLY or item.get("is_unscented"):
            continue
        base = cue_links(fingerprint(item, {}, {}))
        changes = {k: v for k, v in cue_links(enriched[pid]).items() if v > base.get(k, 0)}
        if changes:
            updates[pid] = changes
    if not updates:
        raise ValueError("No additional perfume cues found. Check the perfume source file.")
    return dict(version=1, signature=perfume_signature(catalog), updates=updates)


def apply_bundle(links, catalog, bundle):
    if bundle.get("version") != 1 or bundle.get("signature") != perfume_signature(catalog):
        raise ValueError("Stale perfume cues. Run python -m tools.catalog.build_perfume_cues or set SCENTBOOK_QUIZ_NOTES=catalog.")
    allowed = {p["id"] for p in catalog if p["category"] == "perfume"
               and p["id"] not in MIXED and p["id"] not in CATALOG_ONLY and not p.get("is_unscented")}
    for pid, row in bundle["updates"].items():
        if pid not in allowed or not row or any(
                k not in CUES or type(v) not in (int, float) or not links[pid].get(k, 0) < v <= 1
                for k, v in row.items()):
            raise ValueError(f"Invalid perfume cues for {pid}")
        combined = {**links[pid], **row}
        # Match cue_links summation order even when the JSON keys are sorted.
        links[pid] = {k: combined[k] for k in CUES if k in combined}


def load_links(source, catalog):
    """Load packaged, catalog-only or private research cues."""
    if source in ("catalog", "bundled"):
        fps = build(catalog)
    else:
        artifact = json.loads(Path(source).read_text(encoding="utf8"))
        if (artifact.get("version") != 1 or artifact.get("catalog") != catalog_hash(catalog)
                or set(artifact["products"]) != {p["id"] for p in catalog}):
            raise ValueError("Rebuild the quiz fingerprints for this catalog with python -m tools.evaluation.cold_start_audit")
        fps = artifact["products"]
    links = {pid: cue_links(fp) for pid, fp in fps.items()}
    if source == "bundled":
        apply_bundle(links, catalog, json.loads(BUNDLE.read_text(encoding="utf8")))
    return links
