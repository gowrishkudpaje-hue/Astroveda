-- LOCAL DEVELOPMENT / TEST ONLY.
-- Minimal stand-in for the parts of Supabase the schema depends on, so the
-- migration and its RLS policies can be tested against a plain PostgreSQL.
-- Never run this against a real Supabase project.

do $$ begin create role anon nologin; exception when duplicate_object then null; end $$;
do $$ begin create role authenticated nologin; exception when duplicate_object then null; end $$;

create schema if not exists auth;
grant usage on schema auth to anon, authenticated;

create table if not exists auth.users (
  id uuid primary key,
  email text,
  raw_user_meta_data jsonb default '{}'::jsonb
);

create or replace function auth.uid() returns uuid
language sql stable as $$
  select nullif(
    coalesce(current_setting('request.jwt.claim.sub', true),
             (current_setting('request.jwt.claims', true)::jsonb ->> 'sub')),
    '')::uuid
$$;
grant execute on function auth.uid() to anon, authenticated;

-- The local test login (see README) inserts fake auth users directly.
-- In real Supabase, auth.users is managed by Supabase Auth.
