"""Tune dislike detection using pre-2021 data only. No LLM or network access."""
from collections import Counter
import argparse
import json
from pathlib import Path
import re

import numpy as np

from local_sentiment import DATA, THRESHOLD, classifier, dataset, clean
from step1_products import write_jsonl


# Encode scoped complaints, not unrelated complaints about hair, price or shipping.
SCENT = r'(?:smell\w*|scent\w*|fragrance|perfume|aroma)'
PATTERNS = {
    'negatedpreference': rf"\b(?:not|don't|didn't|can't|cannot|hate|hated|dislike|disliked|disappointed|awful|horrible|terrible|unpleasant) (?:\S+ ){{0,5}}{SCENT}\b",
    'scentcomplaint': rf"\b{SCENT} (?:\S+ ){{0,4}}(?:gross|awful|horrible|terrible|bad|disgusting|unpleasant|nasty|synthetic|chemical|cheap|sickening|rancid|offensive)\b",
    'toointense': r'\b(?:too (?:strong|heavy|sweet|much perfume)|overpowering|overwhelming|headache\w*|migraine\w*|nauseat\w*|cloying)\b',
    'weakfragrance': rf"\b(?:(?:barely|hardly|cannot|can't|couldn't) (?:\S+ ){{0,2}}{SCENT}|{SCENT} (?:\S+ ){{0,3}}(?:weak|fades|gone|lasts only|doesn't last))\b",
    'negatedissue': r"\b(?:not|isn't|wasn't|never) (?:too |very |at all )?(?:strong|overpowering|overwhelming|bad|offensive|heavy)\b",
    'odorfighting': r'\b(?:underarm\w*|armpit\w*|pits|sweat\w*|body odor|odor control|prevents odor|masks odor)\b'
}
RULES = [(label,re.compile(pattern)) for label,pattern in PATTERNS.items()]


def enrich(text):
    flags = [label for label,regex in RULES if regex.search(text)]
    return ' '.join([text,*flags])


def tune(prob,labels):
    """Choose highest recall with >=90% precision and support on calibration people."""
    for step in range(55,96):
        selected = prob >= step/100
        if selected.sum() >= 100 and np.mean(labels[selected]=='dislike') >= .90:
            return step/100
    return THRESHOLD


def apply(model, texts, threshold):
    probabilities = model.predict_proba([enrich(s) for s in texts])
    scores = probabilities.max(axis=1)
    labels = model.classes_[probabilities.argmax(axis=1)]
    accepted = ((labels=='dislike') & (scores>=threshold)) | ((labels=='like') & (scores>=THRESHOLD))
    return np.where(accepted,labels,'abstain'),scores


def measure(pred,actual):
    return {v:dict(predicted=int((pred==v).sum()),agreed=int(((pred==v)&(actual==v)).sum()),
                   reference=int((actual==v).sum())) for v in ['like','dislike']}


def run(archive,data,out):
    train,test,batch = dataset(archive,data,grouped=True)
    # Freeze the later year for calibration. No reviewer or matching text in both.
    boundary=1577836800000
    tune_users={u for u,t,s,y in train if t>=boundary}
    fit=[(s,y) for u,t,s,y in train if u not in tune_users]
    seen={s for s,y in fit}
    val=[(s,y) for u,t,s,y in train if t>=boundary and s not in seen]
    print('fit, tune, test',len(fit),len(val),len(test),flush=True)
    pilot=classifier().fit([enrich(s) for s,y in fit],[y for s,y in fit])
    p=pilot.predict_proba([enrich(s) for s,y in val])[:,list(pilot.classes_).index('dislike')]
    truth=np.array([y for s,y in val])
    threshold=tune(p,truth)
    print('frozen threshold',threshold,flush=True)
    model=classifier().fit([enrich(s) for u,t,s,y in train],[y for u,t,s,y in train])
    pred,_=apply(model,[s for s,y in test],threshold)
    results=measure(pred,np.array([y for s,y in test]))
    labels,scores=apply(model,[clean(r['sentence']) for r in batch],threshold)
    stats=dict(fit=len(train),validation=len(test),calibration=len(val),threshold=threshold,
               calibration_precision=float(np.mean(truth[p>=threshold]=='dislike')),
               results=results,counts=Counter(labels))
    out.mkdir(parents=True,exist_ok=False)
    write_jsonl(out/'private-predictions.jsonl',(
        dict(**{k:r[k] for k in ('review_id','person','parent','product','category','timestamp')},
             polarity=str(v),model_max_probability=float(score))
        for r,v,score in zip(batch,labels,scores)))
    (out/'sentiment.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
    print(stats)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path,default=DATA/'notes')
    args=ap.parse_args()
    run(args.archive,args.data,args.out)
