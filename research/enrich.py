"""Build date-bounded scent profiles from metadata and independent review evidence."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from local_sentiment import DATA, CUTOFF, lines
from recover_reviews import ROOT, member
from step1_products import SOURCES, write_jsonl, MAX_SENTENCES

sys.path.insert(0,str(ROOT))
from model.scent_profile import ACCORDS, NO_SCENT, normalize, extract, vector

CUE=re.compile(r'\b(?:scent\w*|smell\w*|aroma\w*|fragrance\w*|perfume\w*|notes? of|infused with)\b')
NEGATED=re.compile(r"\b(?:no|never|not|doesn t|don t|didn t|wish|expected|instead|unlike|reminds me of my other)\b")
NON_SPECIFIC={'water','sand','aqua','clean','fresh','sweet','soap','grass','minty','airy'}
FUNCTIONAL={'shea','cocoa butter','aloe','oatmeal','coconut','tea tree','almond','honey','rose hips'}
STRENGTH={'strong':r'\b(?:strong|powerful|overpowering|overwhelming|intense)\b',
          'subtle':r'\b(?:subtle|faint|delicate|light|mild|barely there)\b',
          'medium':r'\b(?:moderate|medium|balanced)\b'}
EXCLUDED=re.compile(r'\b(?:variety pack|assorted|mixed scents|multiple fragrances)\b')


def evidence(text, review=False):
    """Avoid 'no rose', ingredient lists and unrelated clauses. Extract near a scent cue."""
    notes=set()
    power=set()
    for sentence in re.split(r'[.!?;\n]|\bbut\b',text.lower()):
        s=normalize(sentence)
        if NEGATED.search(s) or NO_SCENT.search(s):
            continue
        for m in CUE.finditer(s):
            window=s[max(0,m.start()-42):m.end()+55]
            notes.update(extract(window)-NON_SPECIFIC)
            if review:
                for k,regex in STRENGTH.items():
                    if re.search(regex,s[max(0,m.start()-19):m.end()+24]):
                        power.add(k)
    return notes, power


def metadata(raw, split):
    if split:
        return {},'child_only'
    title=raw.get('title') or ''
    scent=(raw.get('details') or {}).get('Scent','') or ''
    if NO_SCENT.search(normalize(title+' '+scent)) or EXCLUDED.search(normalize(title)):
        return {},'conflicting_listing'
    sources=defaultdict(set)
    for t in extract(scent)-{'water','soap','aqua'}:
        sources[t].add('scent_field')
    title_terms=extract(title)-NON_SPECIFIC
    if not CUE.search(normalize(title)):
        title_terms-=FUNCTIONAL
    for t in title_terms:
        sources[t].add('title')
    for field in ('description','features'):
        for t in evidence(raw.get(field) or '')[0]:
            sources[t].add(field)
    if len(sources)>12:
        return {},'check_assortment'
    return sources,'listing'


def inputs(data,archive):
    items={p['id']:p for p in lines(data/'study/catalog.jsonl')
           if p.get('shortlisted') and p['status']=='candidate'}
    with ZipFile(archive) as z:
        with member(z,'step1/products_text.jsonl') as f:
            raw={p['parent_asin']:p for p in map(json.loads,f)}
        with member(z,'step1/variant_splits.csv') as f:
            split={r['parent_asin'] for r in csv.DictReader(f) if r['split_parent']=='True'}
    sources={k:metadata(raw[p['parent_asin']],p['parent_asin'] in split) for k,p in items.items()}
    return items,sources


def collect(data,archive,out):
    items,sources=inputs(data,archive)
    # No statements from any reviewer used for prior labels, evaluation or augmentation.
    blocked={r['person'] for name in ('private-history','private-sample')
             for r in lines(data/f'sampling/{name}.jsonl')}
    with ZipFile(archive) as z, member(z,'step3/review_scent_ratings.csv') as f:
        prior={r['review_id'] for r in csv.DictReader(f)}
    target={(p['parent_asin'],p.get('asin') if sources[k][1]=='child_only' else None): k
            for k,p in items.items() if sources[k][1]=='listing' or (sources[k][1]=='child_only' and p.get('asin'))}
    parents={p for p,_ in target}
    pool=defaultdict(list)
    for name in SOURCES:
        with gzip.open(data/'recovered'/(name+'.jsonl.gz'),'rt',encoding='utf8') as stream:
            for rid,uid,pa,child,ts,helpful,care,sentences in map(json.loads,stream):
                if rid in prior:
                    blocked.add(uid)
                if not care or pa not in parents or not ts or ts>=CUTOFF or uid in blocked:
                    continue
                pid=target.get((pa,child)) or target.get((pa,None))
                if pid and sentences:
                    pool[pa].append((ts,rid,uid,pid,sentences[0]))
    events=[]
    for pa,rows in pool.items():
        seen=set()
        texts=set()
        for ts,rid,uid,pid,text in sorted(rows):
            if uid in blocked or uid in seen or normalize(text) in texts:
                continue
            seen.add(uid)
            texts.add(normalize(text))
            notes,power=evidence(text,True)
            events.append([ts,pid,sorted(notes),sorted(power)])
            if len(seen)>=MAX_SENTENCES:
                break
    out.mkdir(parents=True,exist_ok=False)
    write_jsonl(out/'private-evidence.jsonl',events)
    print(len(events),'independent excerpts across',len(pool),'parents')


def profiles(items,sources,events,cutoff):
    votes=defaultdict(Counter)
    strength=defaultdict(Counter)
    for ts,pid,notes,power in events:
        if ts>=cutoff:
            continue
        votes[pid].update(notes)
        if len(power)==1:
            strength[pid].update(power)
    result={}
    for pid,p in items.items():
        facts,kind=sources[pid]
        tags={t:set(src) for t,src in facts.items()}
        for term,n in (votes[pid].items() if kind in ('listing','child_only') else []):
            if n>=2:
                tags.setdefault(term,set()).add('reviews')
        weights={}
        for t,src in tags.items():
            weights[t]=1. if 'scent_field' in src or len(src)>1 else (.8 if 'title' in src else .6)
        power=strength[pid]
        top,n=next(iter(power.most_common(1)),(None,0))
        intensity=top if n>=3 and n/sum(power.values())>=.67 else None
        result[pid]=dict(id=pid,category=p['category'],kind=kind,
                         notes=sorted(set(weights)-ACCORDS),accords=sorted(set(weights)&ACCORDS),
                         intensity=intensity,evidence={k:sorted(tags[k]) for k in sorted(tags)},
                         vector=vector(weights,intensity))
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('archive',type=Path)
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--out',type=Path,default=DATA/'hybrid')
    args=ap.parse_args()
    collect(args.data,args.archive,args.out)
