"""Optional experimental matcher. Uses the existing quiz, catalog IDs and rating scale."""
from functools import lru_cache

from .feedback import HISTORY_LIMIT
from .personalization import Matcher, clipped
from .scent_profile import adapt, app_vector, similarity

PROFILE_POLICY = "v2+profile-pooling-experimental-1"


def profile_prediction(item, items, base, ratings):
    """Score one first rating from quiz priors and personal history, without Amazon review inputs."""
    def prior(p):
        return base.get(p["id"], base.get(p.get("mix")))

    history = {}
    for rating in ratings:
        pid = rating["id"]
        if pid in items and rating.get("stars") is not None:
            history.setdefault(pid, rating["stars"])
        if len(history) == HISTORY_LIMIT:
            break
    residuals = []
    for pid, stars in history.items():
        if pid != item["id"]:
            other = items[pid]
            residuals.append((other["category"], app_vector(other), stars - prior(other), 1.))
    return clipped(adapt(prior(item), item["category"], app_vector(item), residuals))


class ProfileMatcher(Matcher):
    def __init__(self, catalog, mixes):
        super().__init__(catalog, mixes)
        self.vectors={k:app_vector(item) for k,item in self.items.items()}

    @lru_cache(maxsize=128)
    def related(self, pid):
        # Cache only product data. An account's preferences never enter the cache.
        v=self.vectors[pid]
        return frozenset(k for k,x in self.vectors.items() if k!=pid and similarity(v,x)>0)

    def scores(self,answers,ratings):
        base,_=super().scores(answers,[])
        history={}
        for r in ratings:  # newest first, an edit replaces the earlier opinion
            pid=r['id']
            if pid in self.items and r.get('stars') is not None:
                history.setdefault(pid,r['stars'])
            if len(history)==HISTORY_LIMIT:
                break
        if not history:
            return base,{}
        def prior(pid):
            item=self.items[pid]
            if base:
                return base[item.get('mix',pid)]
            return self.centers.get(item['category'],self.default_center)

        residuals={pid:(self.items[pid]['category'],self.vectors[pid],stars-prior(pid),1.)
                   for pid,stars in history.items()}
        # Without a quiz, do not invent scores for items unrelated to the shelf.
        candidates=self.items if base else set().union(*(self.related(k) for k in history))
        personal={}
        full=list(residuals.values())
        for pid in candidates:
            others=full if pid not in history else [r for k,r in residuals.items() if k!=pid]
            if others:
                personal[pid]=clipped(adapt(prior(pid),self.items[pid]['category'],self.vectors[pid],others))
        return base,personal
