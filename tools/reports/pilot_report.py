"""Offline, aggregate-only reporting and invite administration. Never served by Flask."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import random
import secrets
from statistics import mean
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row

from backend.database import database_url
from backend.pilot import digest


def interval(values):
    if not values:
        return None
    result = dict(mean=round(mean(values), 4), people=len(values), ci95=None)
    if len(values) >= 5:
        rng = random.Random(173)
        draws = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(2000))
        result['ci95'] = [round(draws[i], 4) for i in (49, 1949)]
    return result


def metrics(rows, field):
    by_user = defaultdict(list)
    for r in rows:
        if r[field] is not None:
            by_user[r['member']].append(r)
    errors, close, order = [], [], []
    for group in by_user.values():
        diffs = [abs(r[field] - r['stars']) for r in group]
        errors.append(mean(diffs))
        close.append(mean(d <= .500001 for d in diffs))
        pairs = [(a[field]-b[field])*(a['stars']-b['stars'])
                 for a,b in combinations(group, 2) if a['stars'] != b['stars']]
        if pairs:
            order.append(mean(.5 if d == 0 else int(d > 0) for d in pairs))
    return dict(first_ratings=sum(map(len, by_user.values())), mae_stars=interval(errors),
                within_half=interval(close), pair_accuracy=interval(order))


def comparison(rows, field):
    common = [r for r in rows if r['live'] is not None and r[field] is not None]
    differences = defaultdict(list)
    for r in common:
        differences[r['member']].append(abs(r[field]-r['stars'])-abs(r['live']-r['stars']))
    return {'live':metrics(common,'live'),field:metrics(common,field),
            'mae_delta_vs_live':interval([mean(d) for d in differences.values()])}


def summarize(people, events, outcomes):
    counts = Counter(e['kind'] for e in events)
    def users(kind):
        return {e['member'] for e in events if e['kind'] == kind}
    def reach(kind):
        return dict(events=counts[kind], people=len(users(kind)))
    def products(kind):
        return {(e['member'],e['response_id'],e['product']) for e in events if e['kind']==kind}
    seen = products('impression')
    started = users('quiz_open') | users('quiz_complete')
    engagement = {k:reach(k) for k in ('quiz_open','quiz_complete','impression','recommendation_open',
                    'open','save','unsave','swap','rate','edit','remove','rerate')}
    engagement.update(people=people, quiz_starters=len(started),
                      quiz_completion=round(len(users('quiz_complete'))/len(started),4) if started else None,
                      distinct_recommendations_seen=len(seen),
                      seen_and_opened=len(seen & products('recommendation_open')))
    rated = [r for r in outcomes if r['response_id'] is not None and r['live'] is not None]
    later = [r for r in rated if r['prior_count']>0]
    models = dict(first_ratings=len(outcomes), with_quiz=len(rated),
                  observed_exposure=metrics([r for r in rated if r['exposed']], 'live'),
                  no_recorded_exposure=metrics([r for r in rated if not r['exposed']], 'live'),
                  cold=metrics([r for r in rated if not r['prior_count']], 'live'),
                  after_feedback=comparison(later,'quiz_only'),
                  candidate=comparison(rated,'candidate'), popularity=comparison(rated,'popularity'),
                  versions=sorted({r[k] for r in rated for k in ('live_version','candidate_version') if r[k]}))
    # Group by the model recorded before the first rating. A later retake
    # must not relabel a participant's earlier predictions.
    formats = defaultdict(list)
    for r in rated:
        marker = (r['live_version'] or '').partition('+scent-first-1-')[2]
        formats[marker or 'classic'].append(r)
    models['quiz_formats'] = {key: metrics(rows, 'live') for key, rows in formats.items()}
    from backend.library_api import CATALOG
    coverage = {}
    for c in sorted({p['category'] for p in CATALOG} | {'all'}):
        items = [p for p in CATALOG if c=='all' or p['category']==c]
        selected = [r for r in rated if c=='all' or r['category']==c]
        group = Counter(e['kind'] for e in events if c=='all' or e['category']==c)
        coverage[c] = dict(products=len(items), priced=sum(bool(p.get('offers')) for p in items),
                           failed_searches=group['empty_search'], swaps=group['swap'],
                           impressions=group['impression'], **metrics(selected,'live'))
    return dict(engagement=engagement, performance=models, catalog=coverage,
                shopping={k:reach(k) for k in ('compare','retailer','shopping_search')})


def report(db, team=False):
    # A consistent read, including if a participant is mid-save.
    db.execute("set transaction isolation level repeatable read, read only")
    people = db.execute("select count(*) from pilot_members where team=%s and joined_at is not null",
                        (team,)).fetchone()[0]
    with db.cursor(row_factory=dict_row) as cur:
        events = cur.execute("""select e.* from pilot_events e join pilot_members m on e.member=m.id
                                where m.team=%s""",(team,)).fetchall()
        outcomes = cur.execute("""select o.* from pilot_outcomes o join pilot_members m on o.member=m.id
                                  where m.team=%s""",(team,)).fetchall()
    return dict(cohort='REHEARSAL ONLY' if team else 'Invited guests', **summarize(people,events,outcomes))


def brief(data):
    e,m,s = data['engagement'],data['performance'],data['shopping']
    def val(stat, pct=False):
        if not stat:
            return '—'
        def fmt(v):
            return f'{v:.0%}' if pct else f'{v:.2f}'
        ci = stat['ci95']
        label = fmt(stat['mean'])
        return label + (f' [{fmt(ci[0])}, {fmt(ci[1])}]' if ci else '') + f" (n={stat['people']})"
    lines = [f"# Scentbook pilot · {data['cohort']}", '',
        '## Product engagement', '',
        f"{e['people']} enrolled profiles · {e['quiz_complete']['people']} completed the quiz · {e['rate']['people']} rated a scent.",
        f"{e['seen_and_opened']} of {e['distinct_recommendations_seen']} distinct recommendations with a recorded impression were also opened.",
        f"{e['save']['events']} saves · {e['swap']['events']} swaps · {e['edit']['events']} rating edits.",
        '', '## Prediction quality','',
        f"{m['with_quiz']} of {m['first_ratings']} first ratings had a quiz prediction. Compare within each block on the same items.",
        '', '| Model or subset | Ratings | Mean error in stars | Within half a star | Pair ordering |',
        '|---|---:|---:|---:|---:|']
    def row(name,stats):
        lines.append(f"| {name} | {stats['first_ratings']} | {val(stats['mae_stars'])} | {val(stats['within_half'],True)} | {val(stats['pair_accuracy'],True)} |")
    for name,key in [('First use','cold'),('Score observed','observed_exposure'),('No exposure recorded','no_recorded_exposure')]:
        row(name,m[key])
    for key, stats in sorted(m['quiz_formats'].items()):
        row('Quiz format · '+key, stats)
    for section,other in [('candidate','candidate'),('popularity','popularity'),('after_feedback','quiz_only')]:
        for method in ('live',other):
            row(section.replace('_',' ')+' · '+method.replace('_',' '),m[section][method])
    lines.extend(['','## Catalog gaps','',
        '| Category | Products | With prices | Empty searches | Swaps | First ratings | Mean error |','|---|---:|---:|---:|---:|---:|---:|'])
    for c,r in data['catalog'].items():
        lines.append(f"| {c} | {r['products']} | {r['priced']} | {r['failed_searches']} | {r['swaps']} | {r['first_ratings']} | {val(r['mae_stars'])} |")
    lines.extend(['','## Shopping activity','',
        f"{s['compare']['people']} profiles viewed a comparison. {s['retailer']['people']} opened a retailer link. {s['shopping_search']['people']} searched for offers.",
        '', '## Interpretation','',
        'Each profile carries equal weight. Brackets show 95% bootstrap intervals for at least five profiles. A dash means insufficient data.',
        'The sample is self-selected. People may have seen predictions before rating. Missing exposure signals do not establish blinding. Retailer reviews describe the overall product. Clicks do not establish purchases.',
        'Keep model versions separate across runs. Ratings before and after feedback are compared with the quiz alone on the same later products.'])
    return '\n'.join(lines)+'\n'


def issue(db, count, team):
    codes = [secrets.token_urlsafe(32) for _ in range(count)]
    with db.cursor() as cur:
        cur.executemany("""insert into pilot_members(token_hash,team,expires)
                           values(%s,%s,now()+interval '14 days')""",[(digest(code),team) for code in codes])
    return codes


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('invite','report','withdraw'))
    parser.add_argument('--base')
    parser.add_argument('--count',type=int,default=1)
    parser.add_argument('--team',action='store_true')
    parser.add_argument('--name',default='pilot')
    args=parser.parse_args()
    if not args.name.replace('-','').isalnum():
        parser.error('Use letters, digits or hyphens in the filename.')
    folder=Path(__file__).resolve().parents[2] / 'private_exports'
    folder.mkdir(exist_ok=True,mode=0o700)
    stem=folder/(args.name+('-team' if args.team else ''))
    with psycopg.connect(database_url()) as db:
        if args.action=='invite':
            url=urlsplit(args.base or '')
            if not url.hostname or (url.scheme!='https' and url.hostname not in ('localhost','127.0.0.1')) or not 1<=args.count<=100:
                parser.error('Specify --base https://host and --count 1–100.')
            from backend.library_api import ensure_tables
            ensure_tables(db)
            path=stem.with_suffix('.txt')
            with path.open('x',encoding='utf8') as f:
                path.chmod(0o600)
                for code in issue(db,args.count,args.team):
                    print(f"{url.scheme}://{url.netloc}/?quiz=1#pilot={code}",file=f)
            print('Private invitations saved to',path)
        elif args.action=='withdraw':
            from getpass import getpass
            code=getpass('Paste invitation link privately: ').split('#pilot=')[-1].strip()
            deleted=db.execute("delete from pilot_members where token_hash=%s",(digest(code),)).rowcount
            print(deleted,'pilot records removed, including their events and outcomes. App libraries are unchanged.')
        else:
            data=report(db,args.team)
            stem.with_suffix('.json').write_text(json.dumps(data,indent=2),encoding='utf8')
            stem.with_suffix('.md').write_text(brief(data),encoding='utf8')
            print('Aggregate report written to',stem.with_suffix('.md'))
