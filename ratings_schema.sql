-- Survey answers and star ratings from the app (the real data the model is retrained on).
-- Created by app.py the first time someone saves ratings. Re-running is safe.

create table if not exists survey_responses (
  id bigint generated always as identity primary key,
  visitor_id text not null,             -- anonymous id kept in the visitor's browser
  created_at timestamptz not null default now(),
  gender text not null,
  age_range text not null,
  employment text not null,
  wear_frequency text not null,
  scent_clean_linen smallint not null,
  scent_fresh_flowers smallint not null,
  scent_leather smallint not null,
  scent_coconut smallint not null,
  aroma_air_after_rain smallint not null,
  aroma_spring_garden smallint not null,
  aroma_cabin_wood_fire smallint not null,
  aroma_bakery smallint not null,
  perfume_bergamot_lemon smallint not null,
  perfume_rose_peony smallint not null,
  perfume_cedar_sandalwood smallint not null,
  perfume_vanilla_tonka smallint not null
);

create table if not exists product_ratings (
  id bigint generated always as identity primary key,
  response_id bigint not null references survey_responses (id),
  created_at timestamptz not null default now(),
  product_id text not null,             -- stable app ID (ASIN or care ID)
  category text not null,
  stars real not null check (stars between 0.5 and 5 and stars * 2 = floor(stars * 2)),
  smelled boolean not null default false,  -- "I've smelled this"
  shown_rank smallint not null,         -- position in the list the person saw (1 = first)
  wildcard boolean not null default false, -- the "something different" slot
  predicted_rating real,                -- what the model predicted when it was shown
  model_version text not null,
  unique (response_id, product_id)
);

-- Upgrade existing installations without rounding previous ratings.
do $$
begin
  if exists (select 1 from information_schema.columns where table_schema = current_schema()
             and table_name = 'product_ratings' and column_name = 'stars' and data_type = 'smallint') then
    alter table product_ratings drop constraint if exists product_ratings_stars_check;
    alter table product_ratings alter column stars type real;
    alter table product_ratings add constraint product_ratings_stars_check
      check (stars between 0.5 and 5 and stars * 2 = floor(stars * 2));
  end if;
end $$;

create table if not exists profiles (
  id text primary key,
  username text unique,
  password_hash text,
  current_response bigint references survey_responses(id)
);

create table if not exists profile_sessions (
  token_hash text primary key,
  profile_id text not null references profiles(id),
  expires timestamptz not null
);

create table if not exists shelf (
  profile_id text references profiles(id),
  product_id text not null,
  saved_at timestamptz,
  rated_at timestamptz,
  stars real check (stars between 0.5 and 5 and stars * 2 = floor(stars * 2)),
  response_id bigint references survey_responses(id),
  primary key (profile_id, product_id)
);

-- Keep a pre-rating estimate for evaluation, including self-selected products.
-- Older ratings have unknown context and remain null.
alter table shelf add column if not exists first_rated_at timestamptz;
alter table shelf add column if not exists prior_prediction real;
alter table shelf add column if not exists prediction_version text;
-- Quiz in effect at first rating, whether or not it suggested this item.
alter table shelf add column if not exists prediction_response_id bigint references survey_responses(id);

-- Keep which products were offered even if a person skips them. A skip is not a rating.
create table if not exists suggestions (
  response_id bigint references survey_responses(id),
  product_id text not null,
  shown_rank smallint not null,
  wildcard boolean not null,
  predicted_rating real not null,
  model_version text not null,
  state text not null default 'current' check (state in ('current','swapped','previous')),
  created_at timestamptz not null default now(),
  primary key (response_id, product_id)
);

alter table profiles add column if not exists sharing boolean not null default false;
create table if not exists follows (
  follower text references profiles(id),
  followed text references profiles(id),
  primary key (follower, followed),
  check (follower <> followed)
);

-- Private catalog corrections stay separate from scent feedback.
create table if not exists catalog_reports (
  profile_id text references profiles(id) on delete cascade,
  product_id text not null,
  reason text not null check (reason in ('photo', 'details', 'duplicate', 'link')),
  note varchar(240) not null default '',
  reported_at timestamptz not null default now(),
  resolved_at timestamptz,
  primary key (profile_id, product_id, reason)
);

-- Self-reported, private purchase follow-ups. Opening a shop link never marks a purchase.
create table if not exists purchase_feedback (
  profile_id text references profiles(id) on delete cascade,
  product_id text not null,
  marked_at timestamptz not null default now(),
  verdict text check (verdict in ('yes', 'close', 'miss')),
  answered_at timestamptz,
  primary key (profile_id, product_id)
);
