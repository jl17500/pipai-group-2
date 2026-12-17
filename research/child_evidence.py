"""Summarize existing capped samples without reusing Amazon stars as fragrance opinions."""
from collections import defaultdict, Counter
import gzip
import json
from pathlib import Path
import re
import sys

from resample import opinion
from step1_products import SOURCES, MAX_SENTENCES

# Same history-preserving sample as the recovery experiment. Keep all
# children distinct, including children mapped to a parent during sampling.
def label(sentence):
    clean = sentence.lower().replace('’', "'")
    if re.search(r"\b(?:body odo[u]?r|pits|armpits|smell of sweat|bad breath|smell of (?:my|his|her)|stain|feet|my bo|not bad|unlike|rather than|smell is gone)\b", clean):
        return ''
    if re.search(r"\b(?:don't|didn't|do not|never|not|no|can't)\b",clean) and not re.search(
            r"\b(?:don't like|didn't like|do not like|can't stand) (?:this |the |its )?(?:smell|scent|fragrance|aroma)\b",clean):
        return ''
    if re.search(r'\b(?:but|however|although|though|except|unless|otherwise|until)\b', clean):
        return ''
    return opinion([clean])[0]


def summarize(data):
    from model.scent_profile import extract
    child_ids = defaultdict(set)
    for source in SOURCES:
        with gzip.open(data/'recovered'/(source+'.jsonl.gz'),'rt') as stream:
            for line in stream:
                _, _, parent, child, _, _, care, _ = json.loads(line)
                if care:
                    child_ids[parent].add(child)
    members = defaultdict(set)
    counter = defaultdict(Counter)
    cues = defaultdict(Counter)
    with open(data/'sampling/private-sample.jsonl') as f:
        for line in f:
            row = json.loads(line)
            parent, child = row['parent'], row['child']
            if row['person'] in members[parent] or len(members[parent]) >= MAX_SENTENCES:
                continue
            members[parent].add(row['person'])
            key = parent,child
            sentence = row['sentence']
            counter[key][label(sentence) or 'abstain'] += 1
            if not re.search(r"\b(?:no|not|unlike|wish|doesn't|isn't|expected|instead)\b", sentence.lower()):
                cues[key].update(extract(sentence))
    result=[]
    for (parent,child),counts in sorted(counter.items()):
        result.append(dict(parent=parent,child=child,observed_children=len(child_ids[parent]),
                           sampled=sum(counts.values()),positive=counts['positive'],negative=counts['negative'],
                           abstain=counts['abstain'], repeated_terms=sorted(k for k,v in cues[parent,child].items() if v>=2)))
    return result


if __name__ == '__main__':
    data=Path(sys.argv[1])
    records=summarize(data)
    (data/'expansion/child-evidence.json').write_text(json.dumps(records))
    print(len(records), {k:sum(r[k] for r in records) for k in ('sampled','positive','negative','abstain')})
