"""Diagnostic for whether previously inferred sentiment can test personalized ranking.

One pair per eligible person. Compare at a common cutoff before either item was
reviewed. Use only earlier ratings by other people for popularity. Fixed lexical
features come from listing titles only. Never use the archive's review-derived
family weights, its product averages, or the stars given to Amazon purchases.
"""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys

from recover_reviews import ROOT
from category_rules import SCENT_RE
sys.path.insert(0, str(ROOT))
from model.personalization import NOTE_FAMILY


def title_families(title):
    return {NOTE_FAMILY[t] for t in SCENT_RE.findall(title.lower()) if t in NOTE_FAMILY}


def evaluate(rows, families):
    people = defaultdict(list)
    for row in sorted(rows,key=lambda r: (r['timestamp'], r['parent'])):
        people[row['person']].append(row)
    # Histories with 3+ entries supply test pairs. Everyone else supplies
    # time-filtered reference data. Never mix a test person's rows into the prior.
    targets = {u for u,g in people.items() if len(g)>=3}
    priors = sorted((r for r in rows if r['person'] not in targets),key=lambda r:r['timestamp'])
    index = 0
    sums, counts = Counter(), Counter()
    def popularity(row):
        cat = row['category']
        mean = (sums[cat]+3*5)/(counts[cat]+5)
        key = row['product']
        return (sums[key]+5*mean)/(counts[key]+5)
    results = Counter(eligible_people=len(targets))
    for u in sorted(targets,key=lambda u:(people[u][-2]['timestamp'],u)):
        a, b = people[u][-2:]
        cutoff = a['timestamp']
        past = [r for r in people[u][:-2] if r['timestamp'] < cutoff]
        if not past:
            results['no_strict_history'] += 1
            continue
        y = a['previous_inferred_rating'] - b['previous_inferred_rating']
        if not y:
            results['same_rating'] += 1
            continue
        while index<len(priors) and priors[index]['timestamp'] < cutoff:
            r = priors[index]
            for key in (r['category'],r['product']):
                sums[key] += r['previous_inferred_rating']
                counts[key] += 1
            index += 1
        def adjustment(row):
            terms = families[row['product']]
            weights = []
            for h in past:
                common = terms & families[h['product']]
                if common:
                    w = len(common)/len(terms | families[h['product']])
                    weights.append((w, h['previous_inferred_rating']-popularity(h)))
            return sum(w*diff for w,diff in weights)/(2+sum(w for w,diff in weights))
        pop = popularity(a)-popularity(b)
        personal = pop+adjustment(a)-adjustment(b)
        results['pairs'] += 1
        results['changed_scores'] += int(abs(pop-personal)>1e-9)
        results['changed_order'] += int((pop>0)-(pop<0) != (personal>0)-(personal<0))
        for key,score in [('popularity',pop),('title_history',personal)]:
            results[key+'_credit'] += 0.5 if score==0 else int(score*y>0)
    return dict(results)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sample',type=Path, default=ROOT/'data'/'sampling')
    ap.add_argument('--catalog',type=Path, default=ROOT/'data'/'study'/'catalog.jsonl')
    args = ap.parse_args()
    families = {r['id']:title_families(r['name'])
                for r in map(json.loads,args.catalog.read_text(encoding='utf8').splitlines())}
    with (args.sample/'private-history.jsonl').open(encoding='utf8') as f:
        result=evaluate(list(map(json.loads,f)), families)
    print(result)
    with (args.sample/'ranking-check.json').open('w',encoding='utf8') as f:
        json.dump(result,f,indent=2)
