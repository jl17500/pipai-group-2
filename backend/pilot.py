"""Private invitation cohort. No public reporting endpoint or client-supplied scores."""
import hashlib
import json
import re
from functools import lru_cache

from flask import g, has_request_context

from model.personalization import score_for
from model.quiz_candidate import QuizCandidate


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def join(db, uid, code):
    if not isinstance(code, str) or not re.fullmatch(r'[\w-]{32,80}', code, re.ASCII):
        raise ValueError("Invalid pilot link.")
    invitation = db.execute("""select id,profile_id from pilot_members
        where token_hash=%s and expires>now() for update""", (digest(code),)).fetchone()
    if not invitation or invitation[1] not in (None, uid) or db.execute(
        "select 1 from pilot_members where profile_id=%s and id<>%s", (uid, invitation[0])
    ).fetchone():
        raise ValueError("Pilot link expired or already used.")
    db.execute("""update pilot_members set profile_id=%s,joined_at=coalesce(joined_at,now())
                  where id=%s""", (uid, invitation[0]))


def active(db, uid):
    result = db.execute("""select id, left(token_hash,16) from pilot_members
        where profile_id=%s and expires>now()""", (uid,)).fetchone()
    return result or (None, None)


def member():
    return getattr(g, 'pilot_member', None) if has_request_context() else None


def event(db, kind, rid, pid=None, category=None, key=None):
    if member():
        db.execute("""insert into pilot_events(member,kind,response_id,product,category,event_key)
            values (%s,%s,%s,%s,%s,%s) on conflict(member,event_key) do nothing""",
                   (member(), kind, rid, pid, category, key))


CLIENT_EVENTS = {'quiz_open', 'empty_search', 'impression', 'score_seen',
                 'open', 'recommendation_open', 'compare', 'retailer', 'shopping_search'}


def ingest(db, data, rid, categories):
    rows = data.get('events')
    if not member() or data.get('tag') != g.pilot_tag:
        raise ValueError("Inactive pilot.")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 25:
        raise ValueError("Invalid event batch.")
    for row in rows:
        if not isinstance(row, dict) or set(row) - {'kind', 'key', 'id', 'category'}:
            raise ValueError("Invalid event.")
        kind, key, pid = row.get('kind'), row.get('key'), row.get('id')
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{32}', key):
            raise ValueError("Invalid event key.")
        if not isinstance(kind, str) or kind not in CLIENT_EVENTS:
            raise ValueError("Unknown event.")
        if kind in ('quiz_open', 'empty_search'):
            category = row.get('category', 'all')
            if pid is not None or not isinstance(category, str) or category not in {'all', *categories.values()}:
                raise ValueError("Invalid category.")
        else:
            if not isinstance(pid, str) or pid not in categories:
                raise ValueError("Invalid product.")
            category = categories[pid]
        if kind in ('impression', 'recommendation_open') and not db.execute(
            "select 1 from suggestions where response_id=%s and product_id=%s", (rid, pid)
        ).fetchone():
            continue
        event(db, kind, rid, pid, category, key)


@lru_cache(maxsize=1)
def experiment():
    from backend.library_api import CATALOG, MIXES
    candidate = QuizCandidate(CATALOG, MIXES)
    version = digest(json.dumps(candidate.weights, sort_keys=True))[:10]
    return candidate, 'synthetic-quiz-1-' + version


def first_rating(db, item, answers, history, rid, scores, version, stars, data):
    """Called under the same profile lock, before any shelf write."""
    pid = item['id']
    if db.execute("""select 1 from pilot_outcomes where member=%s and product=%s""",
                  (member(), pid)).fetchone():
        return False
    live = score_for(item, scores)
    quiz_only = score_for(item, (scores[0], {})) if answers else None
    shadow = shadow_version = None
    if answers:
        predictor, shadow_version = experiment()
        shadow = score_for(item, predictor.scores(answers, history))
    exposed = data.get('seen') is True or bool(db.execute("""select 1 from pilot_events
        where member=%s and product=%s and kind in ('score_seen','impression') limit 1""",
        (member(), pid)).fetchone())
    source = data.get('source')
    if source not in ('log', 'detail'):
        source = 'unknown'
    db.execute("""insert into pilot_outcomes
        (member,product,category,response_id,stars,prior_count,exposed,source,
         live,quiz_only,candidate,popularity,live_version,candidate_version)
        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (member(), pid, item['category'], rid, stars, len(history), exposed, source,
         live, quiz_only, shadow, item.get('average'), version, shadow_version))
    return True
