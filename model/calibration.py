"""Evaluation only. Correct a forecast using the person's earlier signed errors."""
from decimal import Decimal, ROUND_HALF_UP

from .feedback import shrink

VERSION = "capped-personal-1"
CENT = Decimal("0.01")


def valid_score(value):
    return type(value) in (float, int) and 0.5 <= value <= 5


def calibrated_prediction(base, earlier):
    """Return stars and usable pair count. The current label is never an input."""
    if not valid_score(base):
        return None, 0
    total = Decimal(0)
    count = 0
    for stars, forecast in earlier:
        if valid_score(stars) and valid_score(forecast):
            error = Decimal(str(stars)) - Decimal(str(forecast))
            total += max(-1, min(1, error))
            count += 1
    # Cap each miss separately, then shrink toward zero with three neutral misses.
    offset = shrink(total, count, 0).quantize(CENT, rounding=ROUND_HALF_UP)
    return float(max(0.5, min(5, Decimal(str(base)) + offset))), count
