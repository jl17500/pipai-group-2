"""Stream Amazon Reviews 2023 gzip data for the Scentbook handoff.

The output is PRIVATE. It contains pseudonymous keys and excerpts of review
text. Use the same local key for both categories. No network or model calls.
"""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from category_rules import SMELL, SENT_SPLIT, SCENT_RE, SCENT_ALIAS

ROOT = Path(__file__).resolve().parents[1]
PARENT = re.compile(rb'"parent_asin"\s*:\s*"([^"]+)"')
CHILD = re.compile(rb'"asin"\s*:\s*"([^"]+)"')


def member(z, name):
    path, = [s for s in z.namelist() if s.endswith('data/processed/' + name)]
    return io.TextIOWrapper(z.open(path), encoding='utf-8-sig')


def extract(source, handoff, folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    key = folder / 'private.key'
    if not key.exists():
        with key.open('xb') as f:
            f.write(os.urandom(32))
    secret = key.read_bytes()
    legacy = {k.encode() for k in json.loads((ROOT / 'catalog' / 'listings.json').read_text(encoding='utf8'))}
    with ZipFile(handoff) as z, member(z, 'step1/products_parents.csv') as f:
        enrolled = {p['parent_asin'].encode() for p in csv.DictReader(f)}
    totals = Counter()
    counts = Counter()
    terms = defaultdict(Counter)
    final = folder / (name + '.jsonl.gz')
    if final.exists():
        raise FileExistsError(final)
    tmp = folder / (name + '.part')
    with gzip.open(tmp, 'wt', encoding='utf8', compresslevel=1) as out:
        for i, line in enumerate(source, 1):
            if i % 3000000 == 0:
                print(name, i, totals, flush=True)
            pa = PARENT.search(line)
            if not pa:
                totals['missing_parent'] += 1
                continue
            parent = pa[1]
            is_care = parent in enrolled
            if not is_care and parent not in legacy:
                a = CHILD.search(line)
                if not a or a[1] not in legacy:
                    continue
            d = json.loads(line)
            pa = d['parent_asin']
            child = d.get('asin') or pa
            user = d.get('user_id')
            kind = 'care' if is_care else 'legacy'
            totals[kind] += 1
            if not is_care:
                counts[pa, child] += 1
            s = (d.get('title') or '') + '. ' + (d.get('text') or '')
            if not SMELL.search(s):
                continue
            sentences = [t.strip()[:240] for t in SENT_SPLIT.split(s) if SMELL.search(t)][:3]
            if not sentences or not user:
                continue
            totals[kind + '_mention'] += 1
            if not is_care:
                tags = {tag.lower().replace('-', ' ') for t in sentences for tag in SCENT_RE.findall(t)}
                terms[pa, child].update(sorted({SCENT_ALIAS.get(t, t) for t in tags}))
            stamp = d.get('timestamp')
            # Match the supplied dataset's review key for exact joins, never its stars.
            rid = hashlib.sha1(f'{user}|{child}|{stamp}'.encode()).hexdigest()[:16]
            uid = hashlib.blake2b(user.encode(), key=secret, digest_size=12).hexdigest()
            print(json.dumps([rid, uid, pa, child, stamp, d.get('helpful_vote') or 0,
                              is_care, sentences], ensure_ascii=False), file=out)
    totals['read'] = i
    with (folder / (name + '-variants.json')).open('w', encoding='utf8') as f:
        json.dump([[pa, child, n, terms[pa, child]] for (pa, child), n in counts.items()], f)
    (folder / (name + '-counts.json')).write_text(json.dumps(totals), encoding='utf8')
    tmp.replace(final)
    print(name, totals, flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('handoff', type=Path)
    ap.add_argument('name', choices=['Beauty_and_Personal_Care', 'Health_and_Household'])
    ap.add_argument('--raw-dir', type=Path, help='Otherwise read gzip bytes from standard input')
    ap.add_argument('--out', type=Path, default=ROOT / 'data' / 'recovered')
    args = ap.parse_args()
    with gzip.open(args.raw_dir / (args.name + '.jsonl.gz') if args.raw_dir else sys.stdin.buffer, 'rb') as stream:
        extract(stream, args.handoff, args.out, args.name)
