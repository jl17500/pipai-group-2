"""Tests for evidence boundaries and experimental selection. No external data needed."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.evaluation.cold_start_audit import scenarios
from backend.library_api import CATALOG, MIXES
from model.cold_start import (CUES, MIXED, build, candle_notes, catalog_hash, cue_links,
                              fingerprint, identity, load_links, perfume_notes,
                              preferences, quiz_profile, tie_scores)
from model.personalization import Matcher
from model.recommender import top_family
from model.survey_model import GRIDS, person_features


def sweet_quiz(coconut, vanilla):
    answers = next(scenarios())
    ranks = [(vanilla, 2, 3, coconut), (1, 3, 4, 2), (coconut, 2, 3, vanilla)]
    for (grid, options), values in zip(GRIDS.items(), ranks):
        answers.update({f"{grid}_{key}": rank for key, rank in zip(options, values)})
    return answers


class ColdStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fps = build(CATALOG)
        cls.links = {pid: cue_links(fp) for pid, fp in cls.fps.items()}

    def test_coverage_and_exclusions(self):
        self.assertEqual(set(self.fps), {p["id"] for p in CATALOG})
        self.assertEqual(set(CUES), {o for opts in GRIDS.values() for o in opts})
        for pid in MIXED:
            self.assertFalse(self.links[pid])
        for fp in self.fps.values():
            self.assertIsNone(fp["intensity"])
            for weight in cue_links(fp).values():
                self.assertTrue(0 < weight <= 1)
        item = dict(id="free", category="wash", notes=["vanilla"], is_unscented=True)
        self.assertFalse(cue_links(fingerprint(item, {}, {})))

    def test_title_needs_accord_and_rejects_mixed_or_material_clues(self):
        def notes(name, tag="citrus"):
            return candle_notes(dict(name=name, notes=[tag]))
        self.assertEqual(notes("Lemon Verbena scented candle"), ["lemon verbena"])
        self.assertEqual(notes("Lemon candle", "woody"), [])
        self.assertEqual(notes("Lemon and lime gift set"), [])
        self.assertEqual(notes("Tea lights with cotton wick", "aromatic"), [])
        self.assertEqual(notes("Rose gold candle", "floral"), [])
        self.assertEqual(notes("Lemon wax melts"), [])

    def test_pyramid_requires_unique_exact_identity_and_accords(self):
        item = next(p for p in CATALOG if p["id"] == "B0C4CG4NCZ")
        row = dict(brand="byredo", perfume="bal-d-afrique", gender="women and men",
                   accords=";".join(item["notes"]), top_notes="Bergamot, Lemon Blossom",
                   middle_notes="Jasmine", base_notes="Cedarwood")
        layers = perfume_notes([row], [item])[item["id"]]
        self.assertEqual(layers, {"top": ["bergamot"], "middle": ["jasmine"], "base": ["cedar"]})
        self.assertNotEqual(identity("No 5"), identity("No 19"))
        for rows in ([row, row], [dict(row, accords="citrus")], [dict(row, gender="women")],
                     [dict(row, perfume="bal-d-afrique-2025")]):
            self.assertFalse(perfume_notes(rows, [item]))

    def test_no_double_count_and_no_transfer_of_negative_coconut_vote_to_vanilla(self):
        self.assertEqual(cue_links(dict(notes={"lemon": .8}, accords={"citrus": .7})),
                         {"bergamot_lemon": .8})
        prefs = preferences(sweet_quiz(4, 1))
        self.assertGreater(prefs["vanilla"]["relative"], 0)
        self.assertLess(prefs["coconut"]["relative"], 0)
        self.assertNotIn("coconut", prefs["vanilla"]["contributions"])
        with self.assertRaises(ValueError):
            quiz_profile(dict(sweet_quiz(1, 4), scent_coconut=2))

    def test_same_family_preferences_reverse_oil_tie_but_cannot_override_stars(self):
        products = [p for p in CATALOG if p["name"] in {"Creamy Coconut Body Oil", "Vanilla Bean Body Oil"}]
        self.assertEqual(len(products), 2)
        matcher = Matcher(products, MIXES)
        profiles = []
        for quiz, preferred in [(sweet_quiz(1, 4), "Creamy Coconut Body Oil"),
                                (sweet_quiz(4, 1), "Vanilla Bean Body Oil")]:
            profiles.append({k:v for k,v in person_features(quiz).items() if k.startswith("pref_")})
            ties = tie_scores(self.links, quiz)
            base, _ = matcher.scores(quiz, [])
            self.assertEqual(base[products[0]["id"]], base[products[1]["id"]])
            def choose(stars):
                pick = matcher.rank((base, stars), top_family(quiz), quiz["gender"], set(),
                                    count=1, wildcard=False, note_ties=ties)[0]
                self.assertEqual(pick["predicted_rating"], stars.get(pick["product_id"], base[pick["product_id"]]))
                return matcher.items[pick["product_id"]]["name"]
            self.assertEqual(choose({}), preferred)
            other = next(p for p in products if p["name"] != preferred)
            self.assertEqual(choose({other["id"]: base[other["id"]] + .01}), other["name"])
        self.assertEqual(profiles[0], profiles[1])

    def test_artifact_rejects_stale_catalog(self):
        rows = [CATALOG[0]]
        artifact = dict(version=1, catalog=catalog_hash(rows), products=build(rows))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "example.json"
            path.write_text(json.dumps(artifact))
            self.assertEqual(load_links(path, rows), load_links("catalog", rows))
            with self.assertRaises(ValueError):
                load_links(path, [dict(rows[0], name="Different scent")])

    def test_audit_grids_balanced(self):
        samples = list(scenarios())
        self.assertEqual(len(samples), 288)
        for grid, options in GRIDS.items():
            counts = Counter(tuple(a[f"{grid}_{o}"] for o in options) for a in samples)
            self.assertEqual(len(counts), 24)
            self.assertEqual(set(counts.values()), {12})

    def test_bundled_links_match_reference_and_preserve_exclusions(self):
        import hashlib
        links = load_links("bundled", CATALOG)
        from model.personalization import ADDITIONS, AMAZON_CARE
        additions = {p["id"] for p in ADDITIONS + AMAZON_CARE}
        for pid in additions:
            self.assertEqual(links[pid], self.links[pid], pid)
        # Independently recorded from the private preview before packaging.
        original = {pid: row for pid, row in links.items() if pid not in additions}
        self.assertEqual(len(original), 4133)
        self.assertEqual(hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest(),
                         "c5d299760c78587c4cf9ba0970f150c95e076b0da962ac6758cd746a67a611db")
        changed = [p for p in CATALOG if links[p["id"]] != self.links[p["id"]]]
        self.assertEqual(len(changed), 951)
        self.assertTrue(all(p["category"] == "perfume" and p["id"] not in MIXED for p in changed))

    def test_bundle_invalid_inputs(self):
        from model.cold_start import apply_bundle, perfume_signature
        p = next(p for p in CATALOG if p["category"] == "perfume" and p["id"] not in MIXED)
        bundle = dict(version=1, signature=perfume_signature([p]), updates={})
        with self.assertRaisesRegex(ValueError, "Stale"):
            apply_bundle({}, [dict(p, name="Other perfume")], bundle)
        for pid, row in [("unknown", {"leather": 1}), (p["id"], {"invalid": .8}),
                         (p["id"], {"leather": 1.5}), (p["id"], {"leather": True})]:
            with self.assertRaisesRegex(ValueError, "Invalid"):
                apply_bundle({p["id"]: {}}, [p], dict(bundle, updates={pid: row}))
