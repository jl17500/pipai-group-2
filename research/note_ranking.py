"""Offline category and note effects. Never add questions or consume review-derived note tags."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile
import json
import re

import numpy as np
from sklearn.metrics import ndcg_score

from category_rules import SCENT_RE
from compare_history import Shared, prepare, personal, features
from history_check import title_families
from local_sentiment import DATA, lines
from recover_reviews import member

ALIASES = {'cedarwood':'cedar','spearmint':'mint','peppermint':'mint','musk':'musk',
           'berry':'berries','cocoa butter':'cocoa','oatmeal':'oat'}
SKIP = {'unscented','fragrance free','fragrance-free','charcoal','jojoba','argan','avocado','oat'}
ADDITIONAL = re.compile(r'\b(?:powdery|aquatic|spicy|smoky|gourmand|woody|floral|herbal|'
                        r'musky|violet|neroli|yuzu|lily of the valley|iris|tonka|saffron|tuberose|'
                        r'cardamom|black pepper|lemon verbena|orange blossom|white musk|cashmere)\b')


def notes(item, field):
    # Child ASINs can have a different scent from the parent's listing.
    if item.get('sibling_rows',1)>1 or item.get('asin'):
        return set()
    title=item['name'].lower()
    field=field.lower()
    if re.search(r'\b(?:unscented|fragrance[ -]free|variety pack|assorted)\b',field+' '+title):
        return set()
    text=field+' '+title
    tags = SCENT_RE.findall(text)+ADDITIONAL.findall(text)
    return {ALIASES.get(tag,tag) for tag in tags if tag not in SKIP}


def catalog_for(archive,data):
    with ZipFile(archive) as z, member(z,'step2/label_inputs.jsonl') as f:
        fields={r['product_id']:r.get('scent_field') or '' for r in map(json.loads,f)}
    catalog={r['id']:r for r in lines(data/'study/catalog.jsonl') if r['source']=='amazon_2023_beauty'}
    for k,p in catalog.items():
        p['tokens']=notes(p,fields.get(k,''))
    return catalog


def detailed(item):
    out=features(item)
    for term in item['tokens']:
        out['note:'+term]=.5
        out['interaction:'+item['category']+':'+term]=.25
    return out


def similarity_profile(model,target,past,tags):
    # Use the same residual adjustment as the four-family benchmark, with
    # stronger evidence for a shared note within the same category.
    base=model.predict(target)
    residual=total=0.
    for r in past:
        if r['timestamp']>=target['timestamp'] or r['parent']==target['parent']:
            raise ValueError('Target in profile')
        overlap=tags[r['product']] & tags[target['product']]
        w=r['weight']*(1+bool(overlap)*(1+int(r['category']==target['category'])))
        residual+=w*(r['y']-model.predict(r))
        total+=w
    return min(.99,max(.01,base+residual/(5+total)))


def gain(d):
    # Paired person bootstrap. Positive favors the candidate.
    d=np.asarray(d)
    rng=np.random.default_rng(206)
    boot=np.concatenate([d[rng.integers(0,len(d),(20,len(d)))].mean(axis=1) for _ in range(100)])
    return dict(mean=round(float(d.mean()),7),ci95=np.quantile(boot,[.025,.975]).round(7).tolist())


def temporal(data,out,catalog):
    train,test,past=prepare(data,out)
    original,old_test,old_past=prepare(data,data/'experiment')
    assert test==old_test
    family={k:title_families(p['name']) for k,p in catalog.items()}
    tags={k:p['tokens'] for k,p in catalog.items()}
    base,updated=Shared(original,catalog),Shared(train,catalog)
    richer=Shared(train,catalog,detailed)
    groups=defaultdict(list)
    for r in test:
        u=r['person']
        history=past[u]
        scores=[base.predict(r,True),personal(base,r,old_past[u],family),
                personal(updated,r,history,family),personal(richer,r,history,family),
                similarity_profile(richer,r,history,tags)]
        errors=(np.array(scores)-r['y'])**2
        groups['all'].append(errors)
        groups[r['category']].append(errors)
        groups['returning' if history else 'cold'].append(errors)
        if any(tags[h['product']] & tags[r['product']] for h in history):
            groups['same_note'].append(errors)
    report={}
    for label,values in groups.items():
        e=np.array(values)
        report[label]=dict(n=len(e),brier=dict(zip(['popularity','previous','dislikes','note_effects','personal_notes'],
                                               e.mean(axis=0).round(7).tolist())),
                           improvement_vs_previous=gain(e[:,1]-e[:,4]),
                           improvement_vs_dislikes=gain(e[:,2]-e[:,4]))
    snapshot=dict(cutoff='2021-01-01 UTC',experimental=True,intercept=richer.intercept,
                  coefficients=richer.coefficients,term_scale=.5,interaction_scale=.25,
                  product_priors={k:richer.predict(dict(p,product=k)) for k,p in catalog.items()
                                  if p['shortlisted'] and p['status']=='candidate'})
    (out/'offline-notes.json').write_text(json.dumps(snapshot,indent=2,sort_keys=True),encoding='utf8')
    return report


def split_rank(rows):
    # Reserve the last six. Require at least one strictly earlier rating.
    people=defaultdict(list)
    for r in rows:
        people[r['person']].append(r)
    groups=defaultdict(list)
    for u,g in people.items():
        if len(g)<7:
            continue
        g.sort(key=lambda r:(r['timestamp'],r['parent']))
        targets=g[-6:]
        start=targets[0]['timestamp']
        history=[r for r in g[:-6] if r['timestamp']<start]
        if not history or len({r['parent'] for r in g})!=len(g):
            continue
        year=datetime.fromtimestamp(start/1000,tz=timezone.utc).year
        groups[year].append((u,history,targets))
    return groups


def rank_check(data,catalog):
    # Avoid retrospective classifier labels in historical folds. Use prior
    # reference grades only, and never create negatives from unseen products.
    rows=list(lines(data/'sampling/private-history.jsonl'))
    for r in rows:
        r.update(y=(r['previous_inferred_rating']-1)/4,weight=1.)
    groups=split_rank(rows)
    held={u for g in groups.values() for u,_,_ in g}
    family={k:title_families(p['name']) for k,p in catalog.items()}
    tags={k:p['tokens'] for k,p in catalog.items()}
    stats=[]
    mixed=shared=0
    for year,g in sorted(groups.items()):
        cutoff=datetime(year,1,1,tzinfo=timezone.utc).timestamp()*1000
        train=[r for r in rows if r['person'] not in held and r['timestamp']<cutoff and
               r['previous_inferred_rating']!=3]
        train=[dict(r,y=int(r['y']>.5)) for r in train]
        old=Shared(train,catalog)
        model=Shared(train,catalog,detailed)
        for u,history,targets in g:
            truth=np.array([[r['y'] for r in targets]])
            mixed+=int(truth.min()<=.25 and truth.max()>=.75)
            shared+=int(any(tags[h['product']]&tags[r['product']] for h in history for r in targets))
            scores=np.array([[old.predict(r,True),personal(old,r,history,family),
                              personal(model,r,history,family),similarity_profile(model,r,history,tags)]
                             for r in targets]).T
            stats.append([float(ndcg_score(truth,s[None,:],k=5)) for s in scores])
    ndcg=np.array(stats)
    return dict(people=len(stats), with_like_and_dislike=mixed, with_shared_note=shared,
                ndcg5=dict(zip(['popularity','families','note_effects','personal_notes'],ndcg.mean(axis=0).round(6).tolist())),
                improvement_vs_families=gain(ndcg[:,3]-ndcg[:,1]),
                improvement_vs_popularity=gain(ndcg[:,3]-ndcg[:,0]))


def run(archive,data,out):
    catalog=catalog_for(archive,data)
    active=[p for p in catalog.values() if p['shortlisted'] and p['status']=='candidate']
    summary=dict(products=len(active),with_notes=sum(bool(p['tokens']) for p in active),
                 unique_terms=len(set().union(*(p['tokens'] for p in active))))
    summary['binary']=temporal(data,out,catalog)
    summary['top5']=rank_check(data,catalog)
    (out/'performance.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    print(summary['binary']['all'],summary['top5'])


if __name__=='__main__':
    ap=ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path,default=DATA/'notes')
    args=ap.parse_args()
    run(args.archive,args.data,args.out)
