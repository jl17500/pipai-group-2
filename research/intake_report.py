"""Export reviewed product data and aggregate signals. Never read individual reviews."""
import csv
from collections import Counter
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / 'data/expansion'


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def cell(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def write(path, records):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        for row in records:
            writer.writerow({k: cell(v) for k, v in row.items()})
    print(path.name, len(records))


def report(dest):
    dest.mkdir(exist_ok=True, parents=True)
    items = {p['id']: p for p in json.loads((BASE / 'catalog' / 'care.json').read_text())}
    sources = {r['product_id']: r for r in read(BASE / 'catalog' / 'care_sources.csv')}
    approved, amazon = [], {}
    for row in read(BASE / 'research/intake_decisions.csv'):
        p, source = items[row['id']], sources[row['id']]
        if p.get('amazonParent'):
            amazon[p['amazonParent']] = p['category']
        approved.append(dict(**row, brand=p['brand'], name=p['name'], category=p['category'],
                             notes='|'.join(p['notes']), family=p['family'], source=source['source'],
                             source_terms=source['source_terms'], url=p['url'], image=p['image'],
                             listing_average=p.get('average', ''), listing_ratings=p.get('reviewCount', '')))
    write(dest / 'Scentbook-new-products.csv', approved)
    if not (DATA / 'ranked.csv').exists():
        return
    queue = []
    for row in read(DATA / 'ranked.csv'):
        if row['parent'] in amazon:
            continue
        image = DATA / 'images' / (row['parent'] + '.jpg')
        queue.append(dict(status='Review required', cached_image=image.exists(), **row))
    write(dest / 'Scentbook-review-queue.csv', queue)
    stats = {cat: Counter() for cat in set(amazon.values())}
    keys = ('sampled', 'positive', 'negative', 'abstain')
    for row in json.loads((DATA / 'child-evidence.json').read_text()):
        if row['parent'] not in amazon or row['observed_children'] != 1:
            continue
        counts = stats[amazon[row['parent']]]
        counts['one_observed_child'] += 1
        if row['parent'] == row['child']:
            counts['same_id'] += 1
            counts.update({key: row[key] for key in keys})
    totals = Counter(amazon.values())
    write(dest / 'Scentbook-review-signals.csv', [
        dict(category=c, added_amazon=totals[c], one_observed_child=r['one_observed_child'],
             same_id=r['same_id'], **{key: r[key] for key in keys})
        for c, r in sorted(stats.items())])


if __name__ == '__main__':
    report(Path(sys.argv[1]))
