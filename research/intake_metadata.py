"""Compact Amazon Reviews 2023 metadata. Never import prices or raw reviews."""
import gzip
import json
from pathlib import Path
import re
import sys

SOURCES = ('Beauty_and_Personal_Care', 'Health_and_Household')
PARENT = re.compile(rb'"parent_asin"\s*:\s*"([^"]+)"')
TITLE = re.compile(rb'"title":\s*"((?:[^"\\]|\\.)*)"')
WORDS = re.compile(rb'shampoo|conditioner|shower gel|body (wash|lotion|butter|cream|spray|mist|splash)|fragrance mist|deodorant|antiperspirant|(?:body|massage|bath|perfume|hair) oil|laundry|fabric softener|dryer sheet|scent booster',re.I)


def compact(src, out, parents):
    selected = n = 0
    with gzip.open(src, 'rb') as stream, out.with_suffix('.part').open('w') as output:
        for n, line in enumerate(stream,1):
            asin = PARENT.search(line)
            if not asin:
                raise ValueError('Expected Amazon 2023 metadata')
            keep = asin[1] in parents
            if not keep:
                title = TITLE.search(line[:1600])
                if not title or not WORDS.search(title[1]):
                    continue
            p = json.loads(line)
            if not keep and (p.get('rating_number') or 0) < 25:
                continue
            images = [r for r in (p.get('images') or []) if r.get('variant')=='MAIN']
            d = p.get('details') or {}
            record = dict(parent=p['parent_asin'], title=p['title'], brand=d.get('Brand') or p.get('store'),
                stars=p.get('average_rating'), count=p.get('rating_number'), scent=d.get('Scent',''),
                form=d.get('Item Form',''), category=p.get('categories') or [],
                image=images[0].get('large') if images else None, upc=d.get('UPC',''),
                copy=' '.join((p.get('features') or [])+(p.get('description') or []))[:2800])
            print(json.dumps(record,ensure_ascii=False),file=output)
            selected+=1
    out.with_suffix('.part').replace(out)
    print(src.name,n,selected,flush=True)


if __name__=='__main__':
    folder=Path(sys.argv[1])
    parents={r['parent_asin'].encode() for r in map(json.loads,open(sys.argv[2]))
             if r.get('source')=='amazon_2023_beauty'}
    for name in sys.argv[3:] or SOURCES:
        compact(folder/(name+'.gz'),folder/(name+'.jsonl'),parents)
