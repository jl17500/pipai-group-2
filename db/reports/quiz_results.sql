-- Normal signup or quiz completion, one row per ranking version plus a total.
-- Count returned recommendations, not views. Only actual ratings enter the error.
with results as (
  select q.visitor_id, q.id, s.model_version,
         (pick->>'predicted')::numeric as forecast, r.stars::numeric as stars
  from survey_responses q
  join profiles p on p.id=q.visitor_id
  cross join lateral jsonb_array_elements(q.initial_result->'matches') as pick
  join suggestions s on s.response_id=q.id and s.product_id=pick->>'id'
  left join product_ratings r on r.response_id=q.id and r.product_id=s.product_id
      and r.smelled and r.created_at >= s.created_at
  where q.initial_result is not null
    -- Keep the standalone query aligned with tools/reports/eligibility.py.
    and p.username is not null and p.email is not null and p.current_response is not null
    and q.created_at >= coalesce(p.comparison_since, '-infinity')
    and not exists (select 1 from pilot_members m where m.profile_id=p.id and (m.team or m.expires>now()))
)
select coalesce(model_version, 'Total') as model,
       count(distinct visitor_id) as accounts,
       count(distinct id) as quiz_results,
       count(*) as matches_returned,
       count(distinct visitor_id) filter (where stars is not null) as accounts_with_feedback,
       count(stars) as matches_rated,
       round(avg(abs(forecast-stars)), 3) as mean_error_stars
from results
group by grouping sets ((),(model_version))
order by grouping(model_version) desc, model_version;
