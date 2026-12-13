"""Offline scent sentiment triage. Never use overall stars or product identifiers as features."""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from recover_reviews import ROOT, member
from step1_products import SOURCES, write_jsonl

CUTOFF = 1609459200000  # 2021-01-01 UTC
THRESHOLD = .85
DATA = ROOT / 'data'


def lines(path):
    with path.open(encoding='utf8') as f:
        yield from map(json.loads, f)


def clean(text):
    return ' '.join(re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower().replace('’', "'")))


def polarity(rating):
    if not rating or float(rating) == 3:
        return 'unclear'
    return 'like' if float(rating) >= 4 else 'dislike'


def dataset(archive, data, *, grouped=False):
    sample = list(lines(data/'sampling/private-sample.jsonl'))
    people = Counter(r['person'] for r in sample)
    queued = {r['review_id'] for r in lines(data/'sampling/private-queue.jsonl')}
    batch = [r for r in sample if r['review_id'] in queued and people[r['person']]>=3]
    if not batch or len(batch)!=len({r['review_id'] for r in batch}):
        raise ValueError('Expected unique rows in the 3+ batch')
    with ZipFile(archive) as z, member(z,'step3/review_scent_ratings.csv') as f:
        old = {r['review_id']:polarity(r['scent_rating']) for r in csv.DictReader(f)}
    if old.keys() & queued:
        raise ValueError('Existing labels in new batch')
    reference = {}
    blocked = {r['person'] for r in batch}
    blocked.update(r['person'] for r in lines(data/'sampling/private-history.jsonl')
                   if r['timestamp']>=CUTOFF)
    for source in SOURCES:
        with gzip.open(data/'recovered'/(source+'.jsonl.gz'), 'rt', encoding='utf8') as stream:
            for line in stream:
                rid, uid, _, _, ts, _, care, sentences = json.loads(line)
                if care and ts and rid in old:
                    reference.setdefault(rid, (uid,ts,clean(' '.join(sentences)[:300]),old[rid]))
    if len(reference)!=len(old):
        raise ValueError(f'Incomplete review inputs {len(reference)} vs {len(old)}')
    reference = list(reference.values())
    blocked.update(uid for uid,ts,_,_ in reference if ts>=CUTOFF)
    train = [(s,y) for u,t,s,y in reference if s and t<CUTOFF and u not in blocked]
    seen = {s for s,y in train}
    test = [(s,y) for u,t,s,y in reference if t>=CUTOFF and s and s not in seen]
    if grouped:
        train = [(u,t,s,y) for u,t,s,y in reference if s and t<CUTOFF and u not in blocked]
    return train,test,batch


def classifier():
    features = FeatureUnion([
        ('words', TfidfVectorizer(ngram_range=(1,2), min_df=2, sublinear_tf=True)),
        ('spelling', TfidfVectorizer(analyzer='char_wb', ngram_range=(3,5), min_df=4,
                                     max_features=70000, sublinear_tf=True)),
    ])
    return Pipeline([('text', features), ('model', LogisticRegression(C=5, max_iter=350, tol=1e-5))])


def predict(model,texts):
    p = model.predict_proba(texts)
    for label, score in zip(model.classes_[p.argmax(axis=1)], p.max(axis=1)):
        yield str(label) if label!='unclear' and score>=THRESHOLD else 'abstain', float(score)


def run(archive,data,out):
    train,test,batch = dataset(archive,data)
    model = classifier().fit(*zip(*train))
    stats = dict(fit=len(train),validation=len(test),threshold=THRESHOLD)
    pred = list(predict(model,[x for x,y in test]))
    for label in ('like','dislike'):
        mask = [y for (_,y),(v,_) in zip(test,pred) if v==label]
        stats[label] = dict(predicted=len(mask), agreed=mask.count(label),
                            reference=sum(y==label for s,y in test))
    rows = []
    for r,(v,score) in zip(batch,predict(model,[clean(r['sentence']) for r in batch])):
        record = {k:r[k] for k in ('review_id','person','parent','product','category','timestamp')}
        rows.append(dict(record, polarity=v, model_max_probability=score))
    stats['batch'] = len(rows)
    stats['outcomes'] = Counter(r['polarity'] for r in rows)
    stats['categories'] = {cat:Counter(r['polarity'] for r in rows if r['category']==cat)
                           for cat in sorted({r['category'] for r in rows})}
    out.mkdir(parents=True,exist_ok=False)
    write_jsonl(out/'private-predictions.jsonl',rows)
    (out/'sentiment.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
    print(stats,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path,default=DATA/'experiment')
    args=ap.parse_args()
    run(args.archive,args.data,args.out)
