-- AstroVeda AI: initial schema (Supabase / PostgreSQL 15+)
-- Every user-owned table has row-level security keyed on auth.uid().
-- Apply in the Supabase SQL editor or with `supabase db push`.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
do $$ begin
  create type astro_tradition as enum ('north_indian', 'tamil', 'telugu', 'kannada', 'kerala');
exception when duplicate_object then null; end $$;

do $$ begin
  create type app_language as enum ('en', 'hi', 'ta', 'te', 'kn', 'ml');
exception when duplicate_object then null; end $$;

do $$ begin
  create type profile_relation as enum ('self', 'partner', 'family', 'friend', 'other');
exception when duplicate_object then null; end $$;

-- ---------------------------------------------------------------------------
-- users: app-level profile row for each auth.users row
-- ---------------------------------------------------------------------------
create table if not exists public.users (
  id uuid primary key references auth.users (id) on delete cascade,
  display_name text check (char_length(display_name) <= 120),
  preferred_language app_language not null default 'en',
  onboarded_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.astrology_preferences (
  user_id uuid primary key references public.users (id) on delete cascade,
  tradition astro_tradition not null default 'north_indian',
  chart_style text not null default 'north' check (chart_style in ('north', 'south')),
  ayanamsa text not null default 'lahiri' check (ayanamsa in ('lahiri', 'lahiri_vp285', 'raman', 'krishnamurti', 'true_chitrapaksha')),
  node_type text not null default 'mean' check (node_type in ('mean', 'true')),
  dasha_year_days numeric(8,4) not null default 365.25 check (dasha_year_days between 360 and 366),
  theme text not null default 'dark' check (theme in ('dark', 'light', 'system')),
  updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- birth_profiles: one user can keep many (self, partner, family...)
-- ---------------------------------------------------------------------------
create table if not exists public.birth_profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  relation profile_relation not null default 'self',
  full_name text not null check (char_length(full_name) between 1 and 120),
  gender text check (gender in ('female', 'male', 'non_binary', 'prefer_not_to_say')),
  birth_date date not null check (birth_date between '1800-01-01' and '2399-12-31'),
  birth_time time,                       -- null = unknown
  birth_time_uncertainty_minutes smallint not null default 0 check (birth_time_uncertainty_minutes between 0 and 720),
  time_basis text not null default 'zone' check (time_basis in ('zone', 'lmt', 'fixed')),
  fixed_offset_hours numeric(5,2) check (fixed_offset_hours between -14 and 14),
  birthplace text not null check (char_length(birthplace) <= 200),
  state text check (char_length(state) <= 120),
  country text check (char_length(country) <= 120),
  latitude double precision not null check (latitude between -90 and 90),
  longitude double precision not null check (longitude between -180 and 180),
  timezone text not null check (char_length(timezone) <= 64),
  preferred_language app_language not null default 'en',
  tradition astro_tradition not null default 'north_indian',
  consent_confirmed boolean not null default false,  -- consent for profiles of other people
  is_primary boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint consent_for_others check (relation = 'self' or consent_confirmed)
);
create index if not exists birth_profiles_user_idx on public.birth_profiles (user_id, created_at desc);
create unique index if not exists birth_profiles_one_primary on public.birth_profiles (user_id) where is_primary;

-- ---------------------------------------------------------------------------
-- Calculated chart storage (cache of engine output, never hand-edited)
-- ---------------------------------------------------------------------------
create table if not exists public.birth_charts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  profile_id uuid not null references public.birth_profiles (id) on delete cascade,
  engine_version text not null,
  settings jsonb not null,           -- ayanamsa, node, ephemeris source...
  input_hash text not null,          -- hash of birth data + settings
  lagna_longitude double precision not null,
  moon_sign smallint not null check (moon_sign between 0 and 11),
  nakshatra smallint not null check (nakshatra between 0 and 26),
  nakshatra_pada smallint not null check (nakshatra_pada between 1 and 4),
  result jsonb not null,
  created_at timestamptz not null default now(),
  unique (profile_id, input_hash)
);
create index if not exists birth_charts_user_idx on public.birth_charts (user_id);

create table if not exists public.planetary_positions (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  chart_id uuid not null references public.birth_charts (id) on delete cascade,
  planet text not null check (planet in ('sun','moon','mars','mercury','jupiter','venus','saturn','rahu','ketu')),
  longitude double precision not null,
  latitude double precision,
  speed double precision,
  sign smallint not null check (sign between 0 and 11),
  house smallint not null check (house between 1 and 12),
  nakshatra smallint not null check (nakshatra between 0 and 26),
  pada smallint not null check (pada between 1 and 4),
  retrograde boolean not null,
  dignity text not null,
  unique (chart_id, planet)
);
create index if not exists planetary_positions_user_idx on public.planetary_positions (user_id);

create table if not exists public.divisional_charts (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  chart_id uuid not null references public.birth_charts (id) on delete cascade,
  division smallint not null check (division in (1,2,3,7,9,10,12,16,20,24,30,60)),
  lagna_sign smallint not null check (lagna_sign between 0 and 11),
  placements jsonb not null,
  unique (chart_id, division)
);
create index if not exists divisional_charts_user_idx on public.divisional_charts (user_id);

create table if not exists public.dasha_periods (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  chart_id uuid not null references public.birth_charts (id) on delete cascade,
  system text not null default 'vimshottari',
  level smallint not null check (level between 1 and 3),
  lord text not null,
  parent_id bigint references public.dasha_periods (id) on delete cascade,
  starts_at timestamptz not null,
  ends_at timestamptz not null check (ends_at > starts_at)
);
create index if not exists dasha_periods_chart_idx on public.dasha_periods (chart_id, level, starts_at);
create index if not exists dasha_periods_user_idx on public.dasha_periods (user_id);

-- ---------------------------------------------------------------------------
-- Later phases (schema ready, populated in Phase 3+)
-- ---------------------------------------------------------------------------
create table if not exists public.compatibility_reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  profile_a_id uuid references public.birth_profiles (id) on delete set null,
  profile_b_id uuid references public.birth_profiles (id) on delete set null,
  method text not null check (method in ('ashtakoota', 'dasa_porutham', 'combined')),
  tradition astro_tradition not null,
  guna_total numeric(4,1) check (guna_total between 0 and 36),
  koota_scores jsonb,
  result jsonb not null,
  engine_version text not null,
  created_at timestamptz not null default now()
);
create index if not exists compatibility_reports_user_idx on public.compatibility_reports (user_id, created_at desc);

create table if not exists public.porutham_results (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  report_id uuid not null references public.compatibility_reports (id) on delete cascade,
  porutham text not null,
  matched text not null check (matched in ('yes', 'no', 'partial', 'not_applicable')),
  basis jsonb not null,
  unique (report_id, porutham)
);
create index if not exists porutham_results_user_idx on public.porutham_results (user_id);

create table if not exists public.dosha_results (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  chart_id uuid references public.birth_charts (id) on delete cascade,
  report_id uuid references public.compatibility_reports (id) on delete cascade,
  dosha text not null,
  present boolean not null,
  cancelled boolean,
  basis jsonb not null,
  created_at timestamptz not null default now(),
  check (chart_id is not null or report_id is not null)
);
create index if not exists dosha_results_user_idx on public.dosha_results (user_id);

create table if not exists public.prediction_reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  profile_id uuid not null references public.birth_profiles (id) on delete cascade,
  timeframe text not null check (timeframe in ('daily','weekly','monthly','yearly','five_year','ten_year')),
  period_start date not null,
  period_end date not null check (period_end >= period_start),
  category text,
  language app_language not null default 'en',
  basis jsonb not null,     -- the calculated facts the text is derived from
  content jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists prediction_reports_user_idx on public.prediction_reports (user_id, created_at desc);

create table if not exists public.transit_reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  profile_id uuid not null references public.birth_profiles (id) on delete cascade,
  as_of date not null,
  positions jsonb not null,
  content jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists transit_reports_user_idx on public.transit_reports (user_id, created_at desc);

create table if not exists public.card_templates (
  id text primary key,                   -- e.g. 'royal_gold'
  name text not null,
  definition jsonb not null,
  is_active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists public.saved_cards (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  template_id text references public.card_templates (id),
  card_type text not null,
  source_kind text not null,             -- 'chart' | 'compatibility' | 'prediction' | ...
  source_id uuid,
  design jsonb not null,
  privacy jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists saved_cards_user_idx on public.saved_cards (user_id, updated_at desc);

create table if not exists public.chat_history (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  conversation_id uuid not null,
  profile_id uuid references public.birth_profiles (id) on delete set null,
  role text not null check (role in ('user', 'assistant')),
  language app_language not null default 'en',
  content text not null check (char_length(content) <= 20000),
  context_refs jsonb,
  created_at timestamptz not null default now()
);
create index if not exists chat_history_conv_idx on public.chat_history (user_id, conversation_id, created_at);

create table if not exists public.export_history (
  id bigint generated always as identity primary key,
  user_id uuid not null references public.users (id) on delete cascade,
  kind text not null check (kind in ('chart_png','chart_svg','card_png','card_jpg','card_pdf','report_pdf')),
  source_kind text,
  source_id uuid,
  created_at timestamptz not null default now()
);
create index if not exists export_history_user_idx on public.export_history (user_id, created_at desc);

-- ---------------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------------
create or replace function public.touch_updated_at() returns trigger
language plpgsql as $$ begin new.updated_at = now(); return new; end $$;

do $$
declare t text;
begin
  foreach t in array array['users','astrology_preferences','birth_profiles','saved_cards'] loop
    execute format('drop trigger if exists touch_%1$s on public.%1$s', t);
    execute format('create trigger touch_%1$s before update on public.%1$s for each row execute function public.touch_updated_at()', t);
  end loop;
end $$;

-- Create the app user row + default preferences on sign-up.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.users (id, display_name)
  values (new.id, coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'))
  on conflict (id) do nothing;
  insert into public.astrology_preferences (user_id) values (new.id) on conflict (user_id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- Row-level security
-- ---------------------------------------------------------------------------
alter table public.users enable row level security;
drop policy if exists users_self on public.users;
create policy users_self on public.users
  for all to authenticated using (id = auth.uid()) with check (id = auth.uid());

do $$
declare t text;
begin
  foreach t in array array[
    'astrology_preferences','birth_profiles','birth_charts','planetary_positions',
    'divisional_charts','dasha_periods','compatibility_reports','porutham_results',
    'dosha_results','prediction_reports','transit_reports','saved_cards',
    'chat_history','export_history'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('alter table public.%I force row level security', t);
    execute format('drop policy if exists %1$s_owner on public.%1$s', t);
    execute format(
      'create policy %1$s_owner on public.%1$s for all to authenticated '
      'using (user_id = auth.uid()) with check (user_id = auth.uid())', t);
  end loop;
end $$;

-- Child rows must point at a parent the same user owns.
create or replace function public.assert_chart_owner() returns trigger
language plpgsql as $$
begin
  if not exists (select 1 from public.birth_charts c where c.id = new.chart_id and c.user_id = new.user_id) then
    raise exception 'chart does not belong to user';
  end if;
  return new;
end $$;
do $$
declare t text;
begin
  foreach t in array array['planetary_positions','divisional_charts','dasha_periods'] loop
    execute format('drop trigger if exists chart_owner_%1$s on public.%1$s', t);
    execute format('create trigger chart_owner_%1$s before insert or update on public.%1$s for each row execute function public.assert_chart_owner()', t);
  end loop;
end $$;

create or replace function public.assert_profile_owner() returns trigger
language plpgsql as $$
begin
  if not exists (select 1 from public.birth_profiles p where p.id = new.profile_id and p.user_id = new.user_id) then
    raise exception 'profile does not belong to user';
  end if;
  return new;
end $$;
drop trigger if exists profile_owner_birth_charts on public.birth_charts;
create trigger profile_owner_birth_charts before insert or update on public.birth_charts
  for each row execute function public.assert_profile_owner();

-- Templates are public read-only.
alter table public.card_templates enable row level security;
drop policy if exists card_templates_read on public.card_templates;
create policy card_templates_read on public.card_templates for select to anon, authenticated using (is_active);

-- Privileges (Supabase grants these by default; repeated for clarity).
grant usage on schema public to anon, authenticated;
grant select, insert, update, delete on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;
grant select on public.card_templates to anon;
revoke insert, update, delete on public.card_templates from authenticated;

-- Account deletion: a user may delete their own data. Deleting the auth user
-- (done server-side with the service role) cascades to everything above.
create or replace function public.delete_my_data() returns void
language sql security invoker as $$
  delete from public.birth_profiles where user_id = auth.uid();
  delete from public.saved_cards where user_id = auth.uid();
  delete from public.chat_history where user_id = auth.uid();
  delete from public.export_history where user_id = auth.uid();
  delete from public.compatibility_reports where user_id = auth.uid();
$$;
