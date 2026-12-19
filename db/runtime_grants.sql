-- Run after migration as owner in a dedicated Scentbook database.
revoke create on schema public from public;
grant usage on schema public to scentbook_runtime;
grant select, insert, update, delete on
    profiles, profile_sessions, request_limits, survey_responses,
    product_ratings, shelf, suggestions, follows, catalog_reports, purchase_feedback
    to scentbook_runtime;
grant select, update (profile_id, joined_at) on pilot_members to scentbook_runtime;
grant select, insert on pilot_events, pilot_outcomes to scentbook_runtime;
grant usage on all sequences in schema public to scentbook_runtime;
