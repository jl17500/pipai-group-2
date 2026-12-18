"""Optional constraints for the scent-first quiz. Legacy responses stay intact."""
from collections import defaultdict
import re

from .survey_model import ABOUT_YOU, GRIDS, FAMILIES, check_answers

RANKS = [f'{g}_{o}' for g, options in GRIDS.items() for o in options]
# The generated regressor requires reference levels. These give zero for every
# age, work and frequency dummy. Nothing inferred is written to the database.
REFERENCE = dict(age_range='21-24', employment='Student', wear_frequency='Everyday',
                 gender='Prefer not to say')
NOTES = {
    'vanilla': {'vanilla'}, 'coconut': {'coconut'}, 'rose': {'rose', 'rose water'},
    'lavender': {'lavender'}, 'musk': {'musk', 'musky'}, 'smoke': {'smoky', 'smoke'},
    'citrus': {'citrus', 'lemon', 'lime', 'bergamot', 'orange', 'grapefruit', 'yuzu', 'blood orange'},
    'patchouli': {'patchouli'}, 'mint': {'mint', 'peppermint', 'spearmint'},
    'sandalwood': {'sandalwood'}, 'leather': {'leather'}, 'coffee': {'coffee'},
}
STRONG = re.compile(r'\b(?:highly|strong(?:ly)?|heavily) scented\b|\b(?:strong|powerful|intense|bold) (?:scent|fragrances?)\b', re.I)


def tied_families(answers):
    sums = {f: sum(answers[f'{g}_{options[i]}'] for g, options in GRIDS.items())
            for i, f in enumerate(FAMILIES)}
    return [f for f, value in sums.items() if value == min(sums.values())]


def from_storage(row):
    answers = dict(zip([*ABOUT_YOU, *RANKS, 'preferences'], row, strict=True))
    if answers['preferences'] is None:
        del answers['preferences']
    else:
        answers.update(REFERENCE)
    return answers


def version(answers):
    prefs = (answers or {}).get('preferences')
    return '+scent-first-1-' + prefs['mode'] if prefs else ''


class Preferences:
    def __init__(self, catalog):
        self.categories = {p['category'] for p in catalog}
        self.tags = defaultdict(set)
        self.strong = set()
        self.family = {}
        for item in catalog:
            pid, category = item['id'], item['category']
            self.family[pid] = item['family']
            if category == 'candle' and STRONG.search(item['name']):
                self.strong.add(pid)
            tags = set(item['notes'])
            for note, aliases in NOTES.items():
                if tags & aliases:
                    for scope in ('all', category):
                        self.tags[scope, note].add(pid)

    def parse(self, data):
        if not isinstance(data, dict):
            raise ValueError('Please complete the quiz.')
        raw = data.get('preferences')
        required = [*RANKS, 'preferences'] if raw is not None else [*RANKS, *ABOUT_YOU]
        if set(data) != set(required) or any(type(data[k]) is not int for k in RANKS):
            raise ValueError('Please complete the quiz.')
        answers = {**REFERENCE, **data}
        check_answers(answers)
        if raw is None:
            return answers
        if (not isinstance(raw, dict) or set(raw) != {'mode', 'avoid', 'lean', 'strength'}
                or raw['mode'] not in ('rank', 'pairs')
                or raw['strength'] not in ('any', 'subtle', 'bold')
                or not isinstance(raw['avoid'], dict)):
            raise ValueError('Check your scent preferences.')
        ties = tied_families(answers)
        if raw['lean'] is not None and (len(ties) < 2 or raw['lean'] not in ties):
            raise ValueError('Check your favorite scent family.')
        for scope, choices in raw['avoid'].items():
            if (scope not in self.categories | {'all'} or not isinstance(choices, list)
                    or len(choices) > len(NOTES)
                    or any(not isinstance(n, str) or n not in NOTES for n in choices)
                    or len(set(choices)) != len(choices)):
                raise ValueError('Check the notes you want to skip.')
        return answers

    def excluded(self, prefs):
        blocked = set()
        for scope, choices in prefs.get('avoid', {}).items():
            for note in choices:
                blocked.update(self.tags.get((scope, note), ()))
        if prefs.get('strength') == 'subtle':
            blocked.update(self.strong)
        return blocked

    def priority(self, prefs):
        # Only order equal predicted scores. Keep the note weights separate
        # because they are also used in the fourth-slot experiment.
        lean = prefs.get('lean')
        bold = prefs.get('strength') == 'bold'
        if not lean and not bold:
            return {}
        return {pid: 2 * (family == lean) + (bold and pid in self.strong)
                for pid, family in self.family.items()
                if family == lean or (bold and pid in self.strong)}
