"""Compare matched budgets for helpfulness and complete histories. No model calls.

Samples are private. Only aggregate counts, parent IDs and product diagnostics
belong in the review packet. A keyword hit or polarity flag is never a star rating.
"""
import argparse
from collections import defaultdict, Counter
import csv
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import re
from zipfile import ZipFile

from recover_reviews import member, ROOT
from step1_products import SOURCES, write_jsonl, MAX_SENTENCES


NOUN = r'(?:scent|smell|fragrance|aroma)'
POS = r'(?:good|nice|great|lovely|amazing|heavenly|beautiful|wonderful|fantastic|delicious|pleasant|divine|incredible|fresh|awesome)'
NEG = r'(?:bad|horrible|terrible|gross|awful|disgusting|unpleasant|nasty|rancid|overpowering|sickening|too strong)'
VERB = r'(?:smells?|'+NOUN+r' (?:is|was)) (?:(?:so|really|very|absolutely) ){0,2}'
LIKE = re.compile(r"\b(?:(?:love|loved|like|liked|enjoy|enjoyed|adore) (?:the |its |this )?"+NOUN+r"|"+VERB+POS+r"|"+POS+" "+NOUN+r")\b")
DISLIKE = re.compile(r"\b(?:(?:hate|hated|dislike|disliked|can't stand|don't like|didn't like|do not like) (?:the |its |this )?"+NOUN+r"|"+VERB+NEG+r"|"+NEG+" "+NOUN+r")\b")
CAUTION = re.compile(r"\b(?:not|never|no|isn't|wasn't|doesn't|didn't|don't|hardly|wish|would|expected|if|but|however|except|unfortunately|stronger|weaker)\b")


def opinion(sentences):
    hits = {}
    for sentence in sentences:
        lower = sentence.lower().replace('’', "'")
        if DISLIKE.search(lower) and not re.search(r"\b(?:not|never|no|isn't|wasn't|doesn't|if|wish|but)\b",
                                                    lower.replace('do not like', 'dislike')):
            hits['negative'] = sentence
        if LIKE.search(lower) and not CAUTION.search(lower):
            hits['positive'] = sentence
    if len(hits) == 1:
        return next(iter(hits.items()))
    return '', max(sentences, key=len)


@dataclass(slots=True)
class Review:
    rid: str
    uid: str
    parent: str
    child: str
    pid: str
    category: str
    timestamp: int
    helpful: int
    length: int
    sentence: str
    polarity: str
    rating: float | None

    def quality(self):
        return self.helpful, self.length, self.rid


def groups(rows):
    group = defaultdict(list)
    for r in rows:
        group[r.uid].append(r)
    return group


def count_people(rows, legacy):
    users = groups(rows)
    repeats = [g for g in users.values() if len(g) >= 2]
    return dict(rows=len(rows), parents=len({r.parent for r in rows}), people=len(users),
                repeat=len(repeats), three_plus=sum(len(g)>=3 for g in repeats),
                cross_category=sum(len({r.category for r in g})>=2 for g in repeats),
                legacy_mentions=len(users.keys() & legacy))


def compare(rows, cap=MAX_SENTENCES):
    """Choose by history structure only. Do not inspect wording, scores or polarity."""
    by_parent = defaultdict(list)
    for r in rows:
        by_parent[r.parent].append(r)
    baseline = []
    for pool in by_parent.values():
        pool.sort(key=Review.quality, reverse=True)
        baseline.extend(pool[:cap])
    chosen = {}
    used = Counter()
    def add(r):
        if used[r.parent] < cap and r.rid not in chosen:
            used[r.parent] += 1
            chosen[r.rid] = r
    def priority(g):
        return (-min(len(g), 3), -min(len({r.category for r in g}), 2), min(r.rid for r in g))
    histories = [g for g in groups(rows).values() if len(g) > 1]
    for g in sorted(histories, key=priority):
        available = [r for r in g if used[r.parent] < cap]
        if len(available) >= 2:
            for r in available:
                add(r)
    for pool in by_parent.values():
        for r in pool:
            add(r)
    assert used == Counter(r.parent for r in baseline)
    return baseline, list(chosen.values())


def review_pool(folder, handoff, catalog):
    with ZipFile(handoff) as z:
        with member(z, 'step1/variant_splits.csv') as f:
            variants = {(r['parent_asin'], r['child_asin']):r for r in csv.DictReader(f)}
        with member(z, 'step2/products_clean.csv') as f:
            aliases = {a:r['product_id'] for r in csv.DictReader(f) for a in r['merged_ids'].split(';') if a}
        with member(z, 'step3/review_scent_ratings.csv') as f:
            old = {r['review_id']:(r['product_id'],float(r['scent_rating']) if r['scent_rating'] else None)
                   for r in csv.DictReader(f)}
    stats = Counter()
    observed = set()
    legacy = set()
    kept = {}
    for name in SOURCES:
        with gzip.open(folder / (name+'.jsonl.gz'), 'rt', encoding='utf8') as f:
            for line in f:
                rid,uid,parent,child,ts,help,care,sentences = json.loads(line)
                if not care:
                    legacy.add(uid)
                    continue
                stats['raw_mentions'] += 1
                if rid in old:
                    observed.add(rid)
                info = variants.get((parent,child))
                if not info:
                    stats['missing_child_map'] += 1
                    continue
                pid = aliases.get(info['product_id'],info['product_id'])
                if pid not in catalog:
                    stats['outside_clean_catalog'] += 1
                    continue
                p = catalog[pid]
                if not p['shortlisted'] or p['status'] != 'candidate':
                    stats['outside_shortlist_or_ineligible'] += 1
                    continue
                if info['split_parent']=='True' and info['product_id']==parent:
                    stats['ambiguous_child'] += 1
                    continue
                if re.search(r'\b(variety pack|assorted)\b', p['name'], re.I):
                    stats['assortment'] += 1
                    continue
                if not ts:
                    stats['missing_timestamp'] += 1
                    continue
                previous, rating = old.get(rid,(pid, None))
                if previous != pid:
                    stats['disputed_product'] += 1
                    continue
                # Multiple sizes and child reviews cannot create repeat histories.
                key = (uid,p['parent_asin'])
                before = kept.get(key)
                if before:
                    stats['duplicate_user_parent'] += 1
                    if (before.timestamp, before.rid) >= (ts,rid):
                        continue
                polarity, sentence = opinion(sentences)
                kept[key] = Review(rid,uid,p['parent_asin'],child,pid,p['category'],ts,
                                   help,len(' / '.join(sentences)),sentence,polarity,rating)
    stats['step3_keys_found'] = len(observed)
    stats['step3_keys_missing'] = len(old.keys()-observed)
    return list(kept.values()), legacy, stats


def variant_check(folder):
    child_counts = Counter()
    words = defaultdict(Counter)
    for name in SOURCES:
        for pa,ch,n,terms in json.loads((folder/(name+'-variants.json')).read_text(encoding='utf8')):
            child_counts[pa,ch] += n
            words[pa,ch].update(terms)
    parents = defaultdict(list)
    for (pa,ch),count in child_counts.items():
        tags = words[pa,ch]
        tag,hits = next(iter(tags.most_common(1)),('',0))
        signal = tag if count>=15 and hits>=3 and hits > sum(tags.values())/2 else ''
        parents[pa].append((ch,count,signal))
    flagged = {pa:values for pa,values in parents.items() if len({v[2] for v in values}-{''})>1}
    return len(parents), sum(len(g)>1 for g in parents.values()), flagged


def run(folder, handoff, catalog_file, out):
    catalog = {p['id']:p for p in map(json.loads,catalog_file.read_text(encoding='utf8').splitlines())
               if p['source']=='amazon_2023_beauty'}
    rows, legacy, stats = review_pool(folder, handoff, catalog)
    helpful, repeat = compare(rows)
    results = {}
    for label,pool in [('eligible',rows), ('already_scored',[r for r in rows if r.rating is not None]),
                       ('helpful', helpful), ('history', repeat)]:
        results[label] = count_people(pool, legacy)
        results[label]['with_prior_rating'] = sum(r.rating is not None for r in pool)
        results[label]['with_direct_phrase'] = sum(bool(r.polarity) for r in pool)
    explicit = [r for r in rows if r.polarity]
    for name, pool in zip(['direct_helpful','direct_history'],compare(explicit)):
        results[name] = count_people(pool,legacy)
        results[name]['mixed_sign_users'] = sum(len({r.polarity for r in g})>1 for g in groups(pool).values())
    agreement = Counter()
    for r in explicit:
        if r.rating is not None:
            agreement[r.polarity + '_checked'] += 1
            agreement[r.polarity + '_agree'] += int(r.rating >= 4 if r.polarity=='positive' else r.rating<=2)
    count, multi, flagged = variant_check(folder)
    summary = dict(filters=stats, sample=results, proxy_check=agreement, legacy_parents=count,
                   legacy_multiple_children=multi, legacy_conflict_flags=len(flagged))
    out.mkdir(parents=True,exist_ok=False)
    print(json.dumps(summary,indent=2))
    (out/'coverage.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    (out/'legacy-flags.json').write_text(json.dumps(flagged,indent=2),encoding='utf8')
    write_jsonl(out/'private-sample.jsonl', (
        dict(review_id=r.rid,person=r.uid,parent=r.parent,child=r.child,product=r.pid,
             category=r.category,timestamp=r.timestamp,sentence=r.sentence,
             previous_inferred_rating=r.rating) for r in repeat))
    write_jsonl(out/'private-history.jsonl', (
        dict(person=r.uid,parent=r.parent,child=r.child,product=r.pid,category=r.category,
             timestamp=r.timestamp,previous_inferred_rating=r.rating)
        for r in rows if r.rating is not None))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('handoff', type=Path)
    ap.add_argument('--folder', type=Path, default=ROOT/'data'/'recovered')
    ap.add_argument('--catalog', type=Path, default=ROOT/'data'/'study'/'catalog.jsonl')
    ap.add_argument('--out', type=Path, default=ROOT/'data'/'sampling')
    args = ap.parse_args()
    run(args.folder,args.handoff,args.catalog,args.out)
