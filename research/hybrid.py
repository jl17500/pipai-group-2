"""Evaluate metadata, partial pooling, sparse collaborative signals and pairwise ranking."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import ndcg_score

from compare_history import Shared, prepare, personal, features
from enrich import inputs, profiles
from history_check import title_families
from local_sentiment import DATA, CUTOFF, lines
from note_ranking import gain, split_rank
from step1_products import write_jsonl
from model.scent_profile import adapt, similarity, app_vector

METHODS=('popularity','four_families','enriched_prior','hierarchy','collaborative')
RANK_METHODS=METHODS+('pairwise',)


def encode(p):
    out=features(p)
    for k,w in p['vector'].items():
        out[k]=.5*w
        out[p['category']+'|'+k]=.25*w
    return out


def group(rows):
    out=defaultdict(list)
    for r in rows:
        out[r['person']].append(r)
    return out


def links(train,fit):
    # Only replicated co-ratings can affect predictions. No single-user edges.
    sums=Counter()
    counts=Counter()
    for rows in group(train).values():
        for a,b in combinations(rows,2):
            if a['parent']==b['parent']:
                continue
            key=tuple(sorted((a['product'],b['product'])))
            sums[key]+=(a['y']-fit.predict(a))*(b['y']-fit.predict(b))
            counts[key]+=1
    return {key:sums[key]/(n+10) for key,n in counts.items() if n>=3}


def context(fit,catalog,past):
    return [(r['category'],catalog[r['product']]['vector'],r['y']-fit.predict(r),r['weight']) for r in past]


def rank_inputs(item,prior,hist):
    category=item['category']
    v=item['vector']
    def effect(category_only):
        pairs=[(d,w*similarity(v,x)**2) for c,x,d,w in hist if not category_only or category==c]
        return sum(d*w for d,w in pairs)/(1+sum(w for _,w in pairs))
    local=[(d,w) for c,x,d,w in hist if category==c]
    return np.array([prior, sum(d*w for d,w in local)/(2+sum(w for d,w in local)),
                     effect(False),effect(True)])


def fit_rank(train,catalog):
    # Hold out the people generating pairwise training examples from prior fitting.
    people=group(train)
    ref=[r for r in train if len(people[r['person']])<3]
    fit=Shared(ref,catalog,encode)
    X=[]
    for rows in people.values():
        if len(rows)<3:
            continue
        rows=sorted(rows,key=lambda r:(r['timestamp'],r['parent']))
        a,b=rows[-2:]
        past=[r for r in rows[:-2] if r['timestamp']<a['timestamp']]
        if not past or a['y']==b['y']:
            continue
        hist=context(fit,catalog,past)
        left=rank_inputs(catalog[a['product']],fit.predict(a),hist)
        right=rank_inputs(catalog[b['product']],fit.predict(b),hist)
        X.append((left-right)*np.sign(a['y']-b['y']))
    if not X:
        return None,0
    X=np.asarray(X)
    clf=LogisticRegression(fit_intercept=False,C=1.)
    clf.fit(np.vstack([X,-X]),[1]*len(X)+[0]*len(X))
    return clf.coef_[0],len(X)


class Hybrid:
    def __init__(self,train,items,profiles_by_id,rank=False):
        self.catalog={k:dict(p,vector=profiles_by_id[k]['vector']) for k,p in items.items()}
        self.family={k:title_families(p['name']) for k,p in items.items()}
        self.base=Shared(train,self.catalog)
        self.fit=Shared(train,self.catalog,encode)
        self.edges=links(train,self.fit)
        self.ranker,self.npairs=fit_rank(train,self.catalog) if rank else (None,0)

    def scores(self,r,past,rank=False):
        if any(h['timestamp']>=r['timestamp'] or h['parent']==r['parent'] for h in past):
            raise ValueError('Only earlier, different products may contribute')
        item=self.catalog[r['product']]
        history=context(self.fit,self.catalog,past)
        prior=self.fit.predict(r)
        value=adapt(prior,item['category'],item['vector'],history)
        value=float(np.clip(value,.01,.99))
        adjustment=0.
        for h,(_,_,residual,w) in zip(past,history):
            key=tuple(sorted((r['product'],h['product'])))
            adjustment+=self.edges.get(key,0.)*residual*w
        result=[self.base.predict(r,True),personal(self.base,r,past,self.family),prior,value,
                float(np.clip(value+adjustment,.01,.99))]
        if rank:
            pair=rank_inputs(item,prior,history)
            result.append(float(pair@self.ranker) if self.ranker is not None else value)
        return result


def temporal(data,out,items,pr):
    train,test,past=prepare(data,data/'notes')
    learner=Hybrid(train,items,pr)
    scores=defaultdict(list)
    for r in test:
        history=past[r['person']]
        values=learner.scores(r,history)
        loss=(np.asarray(values)-r['y'])**2
        scores['all'].append(loss)
        scores[r['category']].append(loss)
        scores['returning' if history else 'cold'].append(loss)
        if any(similarity(pr[h['product']]['vector'],pr[r['product']]['vector']) for h in history):
            scores['overlap'].append(loss)
    summary=dict(train_rows=len(train),replicated_links=len(learner.edges))
    for label,values in scores.items():
        e=np.asarray(values)
        summary[label]=dict(n=len(e),brier=dict(zip(METHODS,e.mean(axis=0).round(7).tolist())),
                           gain_over_family=gain(e[:,1]-e[:,3]),gain_over_popularity=gain(e[:,0]-e[:,3]),
                           collaborative_changes=int(np.count_nonzero(e[:,3]!=e[:,4])))
    snapshot=dict(experimental=True,cutoff='2021-01-01',intercept=learner.fit.intercept,
                  coefficients=learner.fit.coefficients,
                  prior={k:learner.fit.predict(dict(p,product=k)) for k,p in items.items()})
    (out/'research-fit.json').write_text(json.dumps(snapshot,sort_keys=True),encoding='utf8')
    return summary


def top5(data,items,sources,events):
    rows=list(lines(data/'sampling/private-history.jsonl'))
    for r in rows:
        r.update(y=(r['previous_inferred_rating']-1)/4,weight=1.)
    groups=split_rank(rows)
    held={u for g in groups.values() for u,_,_ in g}
    results=[]
    hits=0
    pairs={}
    for year,g in sorted(groups.items()):
        cutoff=datetime(year,1,1,tzinfo=timezone.utc).timestamp()*1000
        train=[dict(r,y=int(r['y']>.5)) for r in rows if r['person'] not in held and
               r['timestamp']<cutoff and r['previous_inferred_rating']!=3]
        pr=profiles(items,sources,events,cutoff)
        model=Hybrid(train,items,pr,rank=True)
        pairs[year]=model.npairs
        for u,history,targets in g:
            hits+=int(any(similarity(pr[h['product']]['vector'],pr[t['product']]['vector'])
                          for h in history for t in targets))
            truth=np.array([[r['y'] for r in targets]])
            predicted=np.array([model.scores(r,history,True) for r in targets]).T
            results.append([ndcg_score(truth,s[None,:],k=5) for s in predicted])
    a=np.array(results)
    return dict(n=len(a),overlap=hits,pairs_per_fit=pairs,
                ndcg5=dict(zip(RANK_METHODS,a.mean(axis=0).round(6).tolist())),
                gain_over_family=gain(a[:,3]-a[:,1]),gain_over_popularity=gain(a[:,3]-a[:,0]),
                pairwise_gain_over_popularity=gain(a[:,5]-a[:,0]))


def run(archive,data,out):
    items,sources=inputs(data,archive)
    events=list(lines(out/'private-evidence.jsonl'))
    pr=profiles(items,sources,events,CUTOFF)
    write_jsonl(out/'candidate-profiles.jsonl',pr.values())
    app=[r for r in lines(data/'study/catalog.jsonl') if r['status']=='app']
    write_jsonl(out/'app-vectors.jsonl',(dict(id=r['id'],vector=app_vector(r)) for r in app))
    coverage=dict(app=len(app),products=len(pr),covered=sum(bool(r['vector']) for r in pr.values()),
                  distinct_notes=sum(bool(r['notes']) for r in pr.values()),
                  independent_excerpts=len(events),known_intensity=sum(bool(r['intensity']) for r in pr.values()),
                  exclusions=Counter(r['kind'] for r in pr.values()))
    summary=dict(coverage=coverage,temporal=temporal(data,out,items,pr))
    print(coverage,summary['temporal']['all'],flush=True)
    summary['ranking']=top5(data,items,sources,events)
    print(summary['ranking'])
    (out/'comparison.json').write_text(json.dumps(summary,indent=2),encoding='utf8')


if __name__=='__main__':
    ap=ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path,default=DATA/'hybrid')
    args=ap.parse_args()
    run(args.archive,args.data,args.out)
