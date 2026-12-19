"""Rank care listings offline. Keep candidates and approved products separate."""
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from category_rules import EXCLUDE_TITLE
from intake_metadata import SOURCES
from model.scent_profile import extract, normalize, NO_SCENT

BASE = Path(__file__).resolve().parents[1]
DATA = BASE/'data/expansion'
RULES = {
    'laundry':r'laundry detergent|laundry pods|fabric softener|dryer sheets?|scent boosters?|laundry scent|in.wash scent|laundry soap|fabric conditioner',
    'deodorant':r'deodorant|anti.?perspirant',
    'mist':r'(?:body|fragrance|fine fragrance) (?:spray|mist|splash)',
    'wash':r'body wash|shower gel|shower cream',
    'shampoo':r'shampoo',
    'conditioner':r'conditioner',
    'oil':r'(?:bath|body|hair|perfume|massage) oils?',
    'lotion':r'body (?:lotion|cream|butter|moisturizer)',
}
RULES = {c:re.compile(r'\b(?:'+s+r')s?\b',re.I) for c,s in RULES.items()}
BAD = re.compile(r'\b(?:unscented|unfragranced|fragrance.free|scent.free|no fragrance|fragrance less|natural scent free|non.scented|variety|assorted|dry shampoo|beard|refill|kit|2.in.1|3.in.1|two.in.one|foot|toilet|face|aroma diffuser|aromatherapy diffuser|dog|flea|litter|tanning|carpet|horse|canine|pet|urine|insect|cleaning spray|room spray|linen spray|trial size|mini|air conditioner|shoe|empty|shampooer|odor eliminator|fabric spray|essential oil blend|repellent|concentrated perfume oils|lotion dispenser|sachets|impression of|sample|nail|bike|clippers)\b',re.I)
GENERIC = set('fresh clean smooth warm soft sweet green floral natural water airy yellow'.split())
def terms(text):
    return extract(re.sub(r'\b(?:rose gold|fresh water|fresh scent technology|honey pot|tea tree brand)\b','',text,flags=re.I))


def classify(title):
    if EXCLUDE_TITLE.search(title) or BAD.search(title):
        return
    hits=[c for c,r in RULES.items() if r.search(title)]
    if len(hits)==1:
        return hits[0]
    if set(hits)=={'laundry','conditioner'}:
        return 'laundry'


def shortlist(rows, limit=180):
    if not 1 <= limit <= 400:
        raise ValueError('limit must be 1 to 400')
    if not rows:
        return []
    prior=sum(p['stars']*p['count'] for p in rows)/sum(p['count'] for p in rows)
    for p in rows:
        p['shrunk']=round((p['stars']*p['count']+50*prior)/(p['count']+50),4)
    ordered=sorted(rows,key=lambda p:(-p['count'],p['parent']))
    popular=ordered[:int(limit*.7)]
    gems=sorted((p for p in ordered[len(popular):] if 50<=p['count']<=1500 and p['stars']>=4.4),
                key=lambda p:(-p['shrunk'],p['parent']))[:limit-len(popular)]
    ids={p['parent'] for p in popular+gems}
    rest=[p for p in ordered if p['parent'] not in ids]
    return [dict(p,pick=label) for label,group in [('popular',popular),('high rated',gems),('coverage',rest)] for p in group][:limit]


def build():
    old=json.loads((BASE/'catalog'/'care.json').read_text())
    existing={normalize(p['brand']) for p in old if not p.get('amazonParent')}
    catalog=[p for p in map(json.loads,open(BASE/'data/study/catalog.jsonl'))]
    legacy={p['id'] for p in catalog if p['source']=='app_v2_model'}
    multiple={p['parent_asin'] for p in catalog if p.get('sibling_rows',0)>1}
    unsafe={p['parent_asin'] for p in catalog if p.get('is_unscented')}
    evidence={r['parent']:r for r in json.loads((DATA/'child-evidence.json').read_text()) if r['observed_children']==1}
    groups=defaultdict(list)
    seen=set()
    for source in SOURCES:
        for p in map(json.loads,open(DATA/(source+'.jsonl'))):
            title=p['title'] or ''
            pid=p['parent']
            if pid in seen or pid in legacy or not p['brand'] or not p.get('image') or not re.fullmatch('[A-Z0-9]{10}',pid): continue
            if (p['count'] or 0)<25 or not 1<=float(p['stars'] or 0)<=5:continue
            cat=classify(title)
            if not cat or len(p['brand'])>44:continue
            scent=str(p['scent'] or '')
            if NO_SCENT.search(normalize(scent+' '+title)) or pid in unsafe or pid in multiple or BAD.search(scent):continue
            a=terms(title)-GENERIC
            b=terms(scent)-GENERIC
            e=evidence.get(pid,{})
            r=set(e.get('repeated_terms',[]))-GENERIC
            if a and b and not a&b: continue
            if a&b:
                basis='scent + title'
                notes=a&b
            elif b&r:
                basis='scent + review signal'
                notes=b&r
            elif b:
                basis='scent field'
                notes=b
            elif a&r:
                basis='title + review signal'
                notes=a&r
            elif a and re.search(r'\b(?:scent|scented|fragrance|aroma|notes of)\b',title,re.I):
                basis='title only'
                notes=a
            elif re.search(r'\b(?:fresh|clean|floral|sweet|powdery)\b',scent,re.I):
                basis='broad scent'
                notes=terms(scent)
            else:
                continue
            if not notes or len(notes)>5: continue
            brand=normalize(p['brand'])
            if not brand:continue
            seen.add(pid)
            groups[cat].append(dict(parent=pid,category=cat,brand=p['brand'],title=title,
                scent=scent,notes='|'.join(sorted(notes)),basis=basis,source=source,
                stars=p['stars'],count=p['count'],image=p['image'],url='https://www.amazon.com/dp/'+pid,
                existing_brand=brand in existing,child_signal=e.get('child',''),sample=e.get('sampled',''),
                positive=e.get('positive',''),negative=e.get('negative',''),abstain=e.get('abstain','')))
    allrows=[]
    for cat, rows in groups.items():
        keep={}
        for p in sorted(rows,key=lambda p:(p['basis']!='scent + title',-p['count'],p['parent'])):
            key=normalize(p['brand']),p['notes']
            keep.setdefault(key,p)
        selected=shortlist(list(keep.values()))
        print(cat,len(rows),len(keep),len(selected),Counter(p['basis'] for p in selected))
        allrows.extend(selected)
    return allrows


if __name__=='__main__':
    rows=build()
    with open(DATA/'ranked.csv','w',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
