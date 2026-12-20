"""One eligibility check for regular-account evaluation. The invitation study is separate."""

# comparison_since is null by default, infinity while off, or the latest restart time.
# Check it on read as well as clearing snapshots when someone opts out.
REGULAR_ACCOUNT = """
    p.username is not null and p.email is not null and p.current_response is not null
    and not exists (select 1 from pilot_members m where m.profile_id=p.id and (m.team or m.expires>now()))
"""

# The snapshot proves this was an eligible first rating, even if the person later
# signed up, took another quiz, edited a rating or re-enabled evaluation.
EVALUATION_ROWS = f"""
    from shelf r
    join profiles p on p.id=r.profile_id
    join survey_responses q on q.id=r.prediction_response_id and q.visitor_id=p.id
    left join suggestions s on (s.response_id,s.product_id)=(r.response_id,r.product_id)
    where {REGULAR_ACCOUNT}
      and r.comparison is not null and r.stars is not null and r.prior_prediction is not null
      and r.first_rated_at >= coalesce(p.comparison_since, '-infinity')
"""
