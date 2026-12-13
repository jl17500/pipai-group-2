"""Create and grade a blinded 64-sentence audit locally. Do not publish the private CSV."""
import argparse
from collections import Counter,defaultdict
import csv
import json
import random
import re
from pathlib import Path

from local_sentiment import DATA, lines


def selection(folder):
    pool = defaultdict(list)
    for r in lines(folder/'private-predictions.jsonl'):
        pool[r['category'],r['polarity']].append(r)
    rng = random.Random(2026)
    chosen = []
    used = set()
    for key in sorted(pool):
        group = sorted(pool[key],key=lambda r:r['review_id'])
        rng.shuffle(group)
        remaining = {'dislike':3,'like':3,'abstain':2}[key[1]]
        for r in group:
            if r['person'] in used:
                continue
            used.add(r['person'])
            chosen.append(r)
            remaining -= 1
            if not remaining:
                break
        if remaining:
            raise ValueError('Too few distinct people to fill blind sample')
    rng.shuffle(chosen)
    return {f'R{i:03}':r for i,r in enumerate(chosen,1)}


def safe(text):
    text = re.sub(r'(?:https?://|www\.)\S+|\S+@\S+|\d{6,}', '[removed]', text)
    text = ' '.join(text.split())
    return "'" + text if text.startswith(('=','+','-','@')) else text


def main(data,folder,grade):
    items = selection(folder)
    path = folder/'private-audit.csv'
    if not grade:
        review = {r['review_id']:r['sentence'] for r in lines(data/'sampling/private-queue.jsonl')}
        with path.open('x',newline='',encoding='utf-8-sig') as f:
            w=csv.writer(f)
            w.writerow(['case','category','sentence','human_label'])
            for i,r in items.items():
                w.writerow([i,r['category'],safe(review[r['review_id']]),''])
        print('Created',len(items),'blind cases in',path)
        return
    with path.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    if len(rows)!=len(items) or {r['case'] for r in rows}!=items.keys():
        raise ValueError('Unexpected audit cases')
    tab=defaultdict(Counter)
    for row in rows:
        label=row['human_label'].strip().lower()
        if label not in ('like','dislike','unclear'):
            raise ValueError('Fill all labels using like, dislike or unclear')
        tab[items[row['case']]['polarity']][label]+=1
    print(json.dumps(tab,indent=2))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--grade',action='store_true')
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--experiment',type=Path,default=DATA/'experiment')
    args=ap.parse_args()
    main(args.data,args.experiment,args.grade)
