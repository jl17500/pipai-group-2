-- Read-only views for a course reviewer. No emails, usernames, password hashes, sessions or demographics.
-- Applied by python -m backend.maintenance reviewer. Re-running is safe.
create schema if not exists review;

-- Registered accounts that have not turned off "Help improve recommendations". Codes replace profile IDs.
create or replace view review.people as
  select 'P' || left(md5(id || 'review'), 8) as person,
         created_at::date as joined, current_response is not null as finished_quiz
  from public.profiles
  where username is not null and coalesce(comparison_since <> 'infinity', true);

create or replace view review.person_codes as
  select id, 'P' || left(md5(id || 'review'), 8) as person
  from public.profiles
  where username is not null and coalesce(comparison_since <> 'infinity', true);

create or replace view review.quiz_answers as
  select q.id as quiz, c.person, q.created_at::date as taken,
         scent_clean_linen, scent_fresh_flowers, scent_leather, scent_coconut,
         aroma_air_after_rain, aroma_spring_garden, aroma_cabin_wood_fire, aroma_bakery,
         perfume_bergamot_lemon, perfume_rose_peony, perfume_cedar_sandalwood, perfume_vanilla_tonka
  from public.survey_responses q join review.person_codes c on c.id = q.visitor_id;

create or replace view review.ratings as
  select c.person, s.product_id, s.stars, s.prior_prediction as predicted_before_rating,
         s.prediction_version as model_version, s.first_rated_at::date as first_rated
  from public.shelf s join review.person_codes c on c.id = s.profile_id
  where s.stars is not null;

create or replace view review.recommendations as
  select g.response_id as quiz, c.person, g.product_id, g.shown_rank, g.wildcard,
         g.predicted_rating, g.model_version, g.created_at::date as shown
  from public.suggestions g
  join public.survey_responses q on q.id = g.response_id
  join review.person_codes c on c.id = q.visitor_id;

-- person_codes holds real profile IDs, so the reviewer gets every view except that one.
grant usage on schema review to scentbook_reviewer;
grant select on review.people, review.quiz_answers, review.ratings, review.recommendations to scentbook_reviewer;
