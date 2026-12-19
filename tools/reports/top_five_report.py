"""Read-only aggregate of the first five recommendations from each quiz response."""
import json

# All five suggestions are inserted in one transaction (now() is constant).
# Restrict to that first batch. Replacements can reuse the same rank.
QUERY = """
with batches as (
  select s.*, min(created_at) over (partition by response_id) as first_at
  from suggestions s
), original as (
  select * from batches where created_at=first_at and shown_rank between 1 and 5
), complete as (
  select response_id from original group by response_id
  having count(*)=5 and count(distinct shown_rank)=5 and count(distinct model_version)=1
), outcomes as (
  select o.model_version, o.response_id, o.shown_rank, o.state, o.predicted_rating, r.stars
  from original o join complete using (response_id)
  left join product_ratings r on r.response_id=o.response_id and r.product_id=o.product_id
     and r.smelled and r.created_at>=o.created_at and r.model_version=o.model_version
)
select model_version, shown_rank, count(*), count(stars),
       count(*) filter (where state='swapped'),
       count(*) filter (where stars>=4),
       round(avg(stars)::numeric,3)::float,
       round(avg(abs(predicted_rating-stars))::numeric,3)::float
from outcomes
group by grouping sets ((model_version),(model_version,shown_rank))
order by model_version,shown_rank nulls first
"""


def report(db):
    rows=[]
    for version,rank,shown,rated,skips,liked,stars,error in db.execute(QUERY):
        rows.append(dict(model=version,rank=rank or 'all',offered=shown,rated=rated,
                         coverage=round(rated/shown,4),swapped=skips,
                         liked_among_rated=round(liked/rated,4) if rated else None,
                         mean_stars=stars,mean_absolute_error=error))
    return rows


if __name__=='__main__':
    import psycopg
    from backend.database import database_url
    with psycopg.connect(database_url()) as db:
        db.read_only=True
        print(json.dumps(report(db),indent=2))
