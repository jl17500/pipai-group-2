"""Combine shadow predictions. No parameters are fitted from account data."""
from math import isfinite

INPUTS = ("live", "quiz_only", "candidate", "no_amazon", "popularity")
VERSION = "equal-available-1"


def ensemble(predictions, *, weights=None):
    """Renormalize over available inputs. A future weight set needs its own version."""
    if weights is None:
        weights = dict.fromkeys(INPUTS, 1.0)
    if weights.keys() != set(INPUTS) or any(not isfinite(w) or w < 0 for w in weights.values()):
        raise ValueError("Expected a finite nonnegative weight for each model.")
    total = mass = 0.0
    count = 0
    for key in INPUTS:
        value = predictions.get(key)
        if value is None or not weights[key]:
            continue
        if not isfinite(value) or not 0.5 <= value <= 5:
            raise ValueError("Invalid star estimate.")
        total += weights[key] * value
        mass += weights[key]
        count += 1
    return (total / mass if mass else None), count
