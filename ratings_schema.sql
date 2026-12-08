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
  product_id text not null,             -- Amazon ASIN, as in model/recommender.py
  category text not null,
  stars smallint not null check (stars between 1 and 5),
  smelled boolean not null default false,  -- "I've smelled this"
  shown_rank smallint not null,         -- position in the list the person saw (1 = first)
  wildcard boolean not null default false, -- the "something different" slot
  predicted_rating real,                -- what the model predicted when it was shown
  model_version text not null,
  unique (response_id, product_id)
);
