"""Balance products within one training split or evaluation slice."""
from collections import Counter


def shared_categories(fit_pool, test_pool):
    """Keep the original line split intact when a rare category only occurs on one side."""
    common = fit_pool.keys() & test_pool.keys()
    if not common:
        raise ValueError("No product categories occur in both splits.")
    return ({k: fit_pool[k] for k in sorted(common)}, {k: test_pool[k] for k in sorted(common)})


def product_weights(products):
    """Give each product equal total weight. Keep mean row weight at one."""
    counts = Counter(products)
    if not counts:
        return []
    average = len(products) / len(counts)
    return [average / counts[pid] for pid in products]
