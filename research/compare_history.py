"""Frozen-time comparison of scent preference models. All fits stay offline."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from history_check import title_families
from local_sentiment import CUTOFF, DATA, lines, polarity

NEW_WEIGHT = .5


def prepare(data, experiment):
    history = list(lines(data/'sampling/private-history.jsonl'))
    predictions = list(lines(experiment/'private-predictions.jsonl'))
    observed = {(r['person'],r['parent']) for r in history}
    if any((r['person'],r['parent']) in observed for r in predictions):
        raise ValueError('Duplicate reviewer and parent across sources')
    for r in history:
        r['polarity'] = polarity(r['previous_inferred_rating'])
        r['weight'] = 1.
    for r in predictions:
        r['weight'] = NEW_WEIGHT
    return partition(history, predictions)


def partition(history, extra):
    # A test answer must be a previously scored review. No user in the test
    # set can contribute to the global training pool, including through a proxy.
    holdout = {r['person'] for r in history if r['timestamp'] >= CUTOFF}
    profiles = defaultdict(list)
    train, targets = [], {}
    for r in history + extra:
        if r['polarity'] not in ('like','dislike'):
            continue
        r = dict(r,y=int(r['polarity']=='like'))
        uid = r['person']
        if r['timestamp'] >= CUTOFF:
            if 'previous_inferred_rating' in r:
                if uid not in targets or (r['timestamp'],r['parent']) < (targets[uid]['timestamp'],targets[uid]['parent']):
                    targets[uid] = r
        elif uid in holdout:
            profiles[uid].append(r)
        else:
            train.append(r)
    test = [targets[u] for u in sorted(targets)]
    assert not {r['person'] for r in train} & holdout
    return train, test, profiles


def features(item):
    cat = item['category']
    out = {'category:'+cat:1.}
    for fam in title_families(item['name']):
        out['family:'+fam] = 1.
        out[cat+':'+fam] = .5
    return out


class Shared:
    def __init__(self, train, catalog, encode=features):
        vectorizer = DictVectorizer()
        X = vectorizer.fit_transform([encode(catalog[r['product']]) for r in train])
        fit = LogisticRegression(max_iter=500, C=.5, tol=1e-6)
        fit.fit(X,[r['y'] for r in train],sample_weight=[r['weight'] for r in train])
        p = fit.predict_proba(vectorizer.transform([encode(p) for p in catalog.values()]))[:,1]
        self.prior = dict(zip(catalog,p))
        self.coefficients = dict(zip(vectorizer.get_feature_names_out(),fit.coef_[0].tolist()))
        self.intercept = float(fit.intercept_[0])
        self.cat = Counter()
        self.total = Counter()
        for r in train:
            for key in (r['category'],r['product']):
                self.cat[key] += r['weight'] * r['y']
                self.total[key] += r['weight']

    def predict(self, r, baseline=False):
        c,k = r['category'],r['product']
        mean = (self.cat[c]+2.5)/(self.total[c]+5) if baseline else self.prior[k]
        return (self.cat[k]+5*mean)/(self.total[k]+5)


def personal(model,target,profile,families,use_families=True):
    # Shrink a user's residual toward zero. Increase weight only for title
    # family overlap, leaving product and category popularity in the prior.
    base = model.predict(target)
    residual = total = 0.
    for r in profile:
        if r['parent']==target['parent'] or r['timestamp']>=target['timestamp']:
            raise ValueError('Profile leaks target or future history')
        shared = families[target['product']] & families[r['product']]
        w = r['weight'] * (1+bool(shared and use_families))
        residual += w*(r['y']-model.predict(r))
        total += w
    return np.clip(base+residual/(5+total),.01,.99)


def comparison(y, scores):
    rng = np.random.default_rng(2026)
    result = {}
    errors = {}
    for name,p in scores.items():
        errors[name] = (p-y)**2
        result[name] = dict(brier=round(float(errors[name].mean()),6),
                            auc=round(float(roc_auc_score(y,p)),4) if len(set(y))>1 else None)
    for before,after in [('popularity','new'),('old','new'),('new_fixed_profile','new'),('offset_only','new')]:
        diff = errors[before]-errors[after]
        boot = np.concatenate([diff[rng.integers(0,len(y),size=(20,len(y)))].mean(axis=1)
                               for _ in range(100)])
        result[before+'_minus_'+after] = dict(gain=round(float(diff.mean()),6),
               ci95=np.round(np.quantile(boot,[.025,.975]),6).tolist())
    return result


def run(data,experiment):
    catalog = {p['id']:p for p in lines(data/'study/catalog.jsonl') if p['source']=='amazon_2023_beauty'}
    families = {k:title_families(p['name']) for k,p in catalog.items()}
    train,test,profiles = prepare(data,experiment)
    original = [r for r in train if r['weight']==1]
    old = Shared(original,catalog)
    new = Shared(train,catalog)
    train_parents = {r['parent'] for r in train}
    snapshot = dict(version='experimental-polarity-1', cutoff_utc='2021-01-01',
                    outcome='binary inferred scent preference', intercept=new.intercept,
                    coefficients=new.coefficients, prior_strength=5, residual_strength=5,
                    new_weight=NEW_WEIGHT,
                    probabilities={k:new.predict(dict(p,product=k)) for k,p in catalog.items()
                                   if p['shortlisted'] and p['status']=='candidate'})
    (experiment/'offline-model.json').write_text(json.dumps(snapshot,indent=2),encoding='utf8')
    scores = defaultdict(list)
    groups = defaultdict(list)
    for i,r in enumerate(test):
        profile = profiles[r['person']]
        earlier = [q for q in profile if q['weight']==1]
        scores['popularity'].append(old.predict(r,baseline=True))
        scores['old'].append(personal(old,r,earlier,families))
        scores['new_fixed_profile'].append(personal(new,r,earlier,families))
        scores['offset_only'].append(personal(new,r,profile,families,False))
        scores['new'].append(personal(new,r,profile,families))
        groups['all'].append(i)
        groups['returning' if profile else 'cold'].append(i)
        if len(profile)>len(earlier):
            groups['added_history'].append(i)
        if r['parent'] not in train_parents:
            groups['unseen_parent'].append(i)
        groups['category_'+r['category']].append(i)
    y = np.array([r['y'] for r in test])
    results = dict(original_train=len(original),new_train=len(train)-len(original),
                   added_profile_rows=sum(len(profiles[test[i]['person']])-
                      sum(q['weight']==1 for q in profiles[test[i]['person']]) for i in groups['added_history']),
                   cutoff='2021-01-01 UTC',test_people=len(test), subsets={})
    for key,index in groups.items():
        if not index:
            continue
        results['subsets'][key] = dict(n=len(index), positive=int(y[index].sum()),
            **comparison(y[index],{k:np.array(v)[index] for k,v in scores.items()}))
    results['family_changed_predictions'] = int(np.sum(np.abs(np.array(scores['offset_only'])-scores['new'])>1e-9))
    (experiment/'comparison.json').write_text(json.dumps(results,indent=2),encoding='utf8')
    print(results)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--experiment',type=Path,default=DATA/'experiment')
    args=ap.parse_args()
    run(args.data,args.experiment)
