"""Count and isolate unseen reviews. This never sends anything to a provider."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from recover_reviews import ROOT, member
from step1_products import MAX_SENTENCES, write_jsonl


def prepare(handoff, folder):
    with ZipFile(handoff) as archive, member(archive, 'step3/review_scent_ratings.csv') as f:
        seen = {row['review_id'] for row in csv.DictReader(f)}
    with (folder/'private-sample.jsonl').open(encoding='utf8') as f:
        sample = list(map(json.loads, f))
    if len({(r['person'],r['parent']) for r in sample}) != len(sample):
        raise ValueError('Duplicate reviewer and parent')
    if max(Counter(r['parent'] for r in sample).values()) > MAX_SENTENCES:
        raise ValueError('Parent cap exceeded')
    n = Counter(r['person'] for r in sample)
    unknown = [r for r in sample if r['review_id'] not in seen]
    queue = sorted((r for r in unknown if n[r['person']] >= 2),
                   key=lambda r: (-min(3, n[r['person']]), r['person'], r['timestamp']))
    summary = dict(unseen=len(unknown), repeat_unseen=len(queue),
                   three_plus_unseen=sum(n[r['person']] >= 3 for r in queue),
                   repeat_by_category=Counter(r['category'] for r in queue))
    write_jsonl(folder/'private-queue.jsonl',
                (dict(review_id=r['review_id'],sentence=r['sentence']) for r in queue))
    (folder/'queue-counts.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    print(summary)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('handoff',type=Path)
    ap.add_argument('--sample',type=Path, default=ROOT/'data'/'sampling')
    args = ap.parse_args()
    prepare(args.handoff,args.sample)
