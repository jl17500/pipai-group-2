"""Common features for offline fitting and online scoring. Inputs are prior ratings only."""
HISTORY_LIMIT = 40


def affinity(tags, other):
    return (2 * len(tags & other) / (len(tags) + len(other))) ** 2 if tags and other else 0


def shrink(total, count, center):
    return (total - count * center) / (3 + count)


def features(center, item_effect, total, count, weighted, mass):
    bias = shrink(total, count, center)
    return (1, item_effect, bias, (weighted - (center + bias) * mass) / (1 + mass))


def estimate(weights, x):
    return sum(w * v for w, v in zip(weights, x))
