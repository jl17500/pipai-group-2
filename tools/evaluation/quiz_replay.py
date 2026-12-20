"""Read-only, within-person diagnostic for later quiz simplification.

Never changes quiz questions or the answers in PostgreSQL. Only aggregate errors
are returned. The replay has no access to ratings edited after the prediction.
"""
from collections import defaultdict
import json
from statistics import mean

from backend.library_api import CATALOG, KEYS, MIXES
from model.feedback import HISTORY_LIMIT
from model.quiz_preferences import REFERENCE
from model.personalization import Matcher, clipped, score_for
from model.profile_matcher import ProfileMatcher
from model.survey_model import FAMILIES, GRIDS, person_features, predict_rating

QUERY = f"""
select s.profile_id,s.product_id,s.stars,s.rated_at,s.first_rated_at,
       q.id,{','.join('case when q.preferences is null then q.' + k + ' end' if k in REFERENCE else 'q.' + k for k in KEYS)}
from shelf s left join survey_responses q
  on q.id=s.prediction_response_id and q.visitor_id=s.profile_id
     and q.created_at<=s.first_rated_at
where s.stars is not null
order by s.profile_id,s.first_rated_at,s.product_id
"""


def quiz_prior(matcher,pid,answers,omit=None):
    person=person_features(answers)
    if omit:
        # Exact expectation of the linear predictor before clipping, across
        # the 24 possible orderings of the withheld ranking.
        for family,option in zip(FAMILIES,GRIDS[omit]):
            key=f'q_{omit}_{option}'
            person['pref_'+family]+=(1.5-person[key])/len(GRIDS)
            person[key]=1.5
    item=matcher.items[pid]
    if 'mix' in item:
        cat,shares=matcher.mixes[item['mix']]
        return clipped(predict_rating(person,cat,shares))
    return clipped(mean(predict_rating(person,c,matcher.care[pid]) for c in matcher.centers))


def replay(rows):
    current=Matcher(CATALOG,MIXES)
    experimental=ProfileMatcher(CATALOG,MIXES)
    errors=defaultdict(lambda:defaultdict(list))
    log=defaultdict(list)
    for uid,pid,stars,rated,first,rid,*values in rows:
        if pid not in current.items:
            continue
        if rid and first:
            earlier=[dict(id=p,stars=s) for t,p,s in sorted(log[uid],reverse=True) if t<first and p!=pid]
            earlier=earlier[:HISTORY_LIMIT]
            answers=dict(zip(KEYS,values))
            # Replay the same reference levels used for scent-first scores.
            if all(answers[k] is None for k in REFERENCE):
                answers.update(REFERENCE)
            e=errors[uid]
            for omit in [None,*GRIDS]:
                key='quiz_only' if omit is None else 'neutral_'+omit
                e[key].append(abs(stars-quiz_prior(current,pid,answers,omit)))
            if earlier:
                for name,matcher in [('existing_history',current),('experimental_history',experimental)]:
                    value=score_for(matcher.items[pid],matcher.scores(answers,earlier))
                    e[name].append(abs(stars-value))
        if rated:
            log[uid].append((rated,pid,stars))
    output={}
    for key in ['quiz_only',*('neutral_'+g for g in GRIDS),'existing_history','experimental_history']:
        groups=[d[key] for d in errors.values() if d.get(key)]
        output[key]=dict(profiles=len(groups),ratings=sum(map(len,groups)),
                         mae=round(mean(mean(g) for g in groups),5) if groups else None)
    return output


if __name__=='__main__':
    import psycopg
    from backend.database import database_url
    with psycopg.connect(database_url()) as db:
        db.read_only=True
        print(json.dumps(replay(db.execute(QUERY)),indent=2))
