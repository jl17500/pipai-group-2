"""Build an offline catalog with stable app IDs and a separate Amazon candidate pool."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys
import unicodedata
from zipfile import ZipFile

from recover_reviews import member, ROOT
from step1_products import from_handoff, write_jsonl
sys.path.insert(0, str(ROOT))
from model.personalization import care_mix
from model.recommender import PRODUCTS

CATEGORIES = {'body mist': 'mist', 'body wash': 'wash', 'oils': 'oil'}
EXCLUDE = set('for the of with by hair body skin shampoo conditioner oil oils and or scent scented '
              'laundry detergent deodorant wash lotion cream plus spray mist fl oz ml liquid bar '
              'size free moisturizer moisturising natural stick'.split())


def clean(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.findall('[a-z0-9]+', s)


def words(s):
    return {w for w in clean(s) if w not in EXCLUDE and len(w) > 1}


def brand(s):
    return ''.join(clean(s)).removesuffix('store')


def possible_links(care, amazon, sources):
    """Review leads only, never transfer labels, prices, or ratings on a title match."""
    index = defaultdict(list)
    for p in amazon:
        index[brand(p['brand']), p['category']].append(p)
    for product in care:
        src = sources.get(product['id'], {})
        tokens = words(product['name'])
        for p in index[brand(product['brand']), product['category']]:
            title = p['name'].lower()
            app_name = product['name'].lower()
            overlap = tokens & words(title)
            # Named editions, packaging and physical forms can share most of a title.
            if any(w.isdigit() and w not in overlap for w in tokens):
                continue
            if p['is_unscented'] or 'variety pack' in title or 'assorted' in title:
                continue
            if p['variant_scent'] and not (words(p['variant_scent']) & tokens):
                continue
            if product['category'] == 'laundry':
                if re.search(r'fabric softener|flings|dryer sheets?|scent booster', title):
                    continue
                if any(w in title and w not in app_name for w in ['blasters', 'botanical', 'burst']):
                    continue
                if 'botanical' in app_name and 'botanical' not in title:
                    continue
                if any(w in app_name and w not in title for w in ['powder', 'pods', 'liquid']):
                    continue
                if any(w in title and w not in app_name for w in
                       ['pods', 'powder', 'oxiclean', 'downy', 'hygienic', 'simply', 'febreze', 'plus', 'sport']):
                    continue
            if 'body cream' in app_name and 'cream' not in title:
                continue
            hints = []
            if src.get('candidate_parent_asin') == p['parent_asin']:
                hints.append('previous lead')
            if tokens and tokens <= overlap:
                hints.append('all distinctive words')
            elif len(overlap) >= 2 and len(overlap) >= .6 * len(tokens):
                hints.append('partial title')
            elif brand(product['name']) == brand(p['name'].replace(p['brand'], '')):
                hints.append('same title')
            if not hints and product['name'].lower() in p['name'].lower():
                hints.append('title substring')
            if not hints:
                continue
            flags = []
            if p['variant_scent'] or p['sibling_rows'] > 1:
                flags.append('variant')
            if re.search(r'\b(refill|variety|pack|bundle|assorted)\b', p['name'], re.I):
                flags.append('pack or refill')
            size = re.compile(r'(\d+(?:\.\d+)?)\s*(?:fl\.?\s*)?(oz|ml)\b', re.I)
            a, b = size.search(src.get('variant_title') or ''), size.search(title)
            if a and b and a[2].lower() == b[2].lower():
                flags.append('same stated size' if float(a[1]) == float(b[1]) else 'size differs')
            if re.search(r'\bpowder\b', product['name'], re.I) and 'liquid' in p['name'].lower():
                flags.append('different format')
            if re.search(r'\bliquid\b', product['name'], re.I) and re.search('pods|powder', p['name'], re.I):
                flags.append('different format')
            yield [product['id'], product['brand'], product['category'], product['name'],
                   src.get('variant_title'), p['id'], p['name'], p['variant_scent'],
                   ', '.join(hints), ', '.join(flags), product['url'],
                   'https://www.amazon.com/dp/' + (p['asin'] or p['parent_asin'])]


def normalized(p):
    mass = sum(p['shares'].values())
    if p['is_unscented']:
        return None, 'unscented'
    if mass <= 0 or min(p['shares'].values()) < 0 or abs(mass-1) > .005:
        return None, 'missing family'
    return {k: v/mass for k, v in p['shares'].items()}, 'candidate'


def build(handoff, out):
    with ZipFile(handoff) as z, member(z, 'step5/products.jsonl') as f:
        records = [json.loads(line) for line in f]
    care = json.loads((ROOT / 'catalog' / 'care.json').read_text(encoding='utf8'))
    with (ROOT/'catalog'/'care_sources.csv').open(encoding='utf-8-sig') as f:
        sources = {r['product_id']: r for r in csv.DictReader(f)}
    old = {p['id']: p for p in records if p['source'] == 'care_json'}
    app = [p for p in records if p['source'] == 'app_v2_model']
    if [p['id'] for p in app] != [r[0] for r in PRODUCTS]:
        raise ValueError('Legacy ID/order mismatch. Check app and archive versions.')
    if old.keys() - {p['id'] for p in care}:
        raise ValueError('Unresolved original care ID')
    for p in app:
        p.update(status='app', app_category=p['category'])
    for p in care:
        app.append(dict(id=p['id'], source='preview', name=p['name'], brand=p['brand'],
                        category=p['category'], app_category=p['category'], status='app',
                        notes=p['notes'], shares=care_mix(p), avg_stars=p.get('average'),
                        rating_count=p.get('reviewCount'), care=p))
    amazon = [p for p in records if p['source'] == 'amazon_2023_beauty']
    sizes = Counter(p['parent_asin'] for p in amazon)
    selection, _ = from_handoff(handoff, {r[0] for r in PRODUCTS})
    for p in amazon:
        p['category'] = CATEGORIES.get(p['category'], p['category'])
        p['app_category'] = p['category']
        p['raw_shares'] = p['shares']
        p['shares'], p['status'] = normalized(p)
        p['sibling_rows'] = sizes[p['parent_asin']]
        p['parent_rating_count'] = p.pop('rating_count')
        p['shortlisted'] = p['parent_asin'] in selection
        p['review_required'] = True
    if len({p['id'] for p in app + amazon}) != len(app)+len(amazon):
        raise ValueError('Duplicate ID')
    out.mkdir(parents=True, exist_ok=False)
    write_jsonl(out/'catalog.jsonl', app + amazon)
    links = list(possible_links(care, amazon, sources))
    with (out/'possible-links.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['app_id','brand','category','app_name','app_size_or_variant','candidate_id',
                    'amazon_title','variant_hint','reason','check','app_url','listing_url'])
        for row in links:
            w.writerow(["'" + x if isinstance(x,str) and x.lstrip().startswith(('=', '-', '+', '@'))
                        else x for x in row])
    summary = dict(app=len(app), amazon=len(amazon), added_care=sum(p['id'] not in old for p in care),
                   changed_notes=sum(p['id'] in old and old[p['id']]['notes'] != p['notes'] for p in care),
                   normalized=sum(p['shares'] is not None and abs(sum(p['raw_shares'].values())-1) > 1e-6 for p in amazon),
                   status=Counter(p['status'] for p in amazon), parents=len(selection),
                   links=len(links), linked_preview_items=len({row[0] for row in links}))
    print(summary)
    (out/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('handoff', type=Path)
    ap.add_argument('--out', type=Path, default=ROOT/'data'/'catalog')
    args = ap.parse_args()
    build(args.handoff, args.out)
