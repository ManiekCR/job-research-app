-- Minijob board. Deliberately separate from jobs / scrape_runs, so nothing in
-- the main job search (dashboard, scoring, badges) ever sees these rows.
--
-- The worker upserts on (user_id, source, external_id) and leaves `status` and
-- `first_seen_at` out of its payload, so a rescan never overwrites them.
create table minijobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  -- Where it was first found; sources_seen lists every source that had it.
  source text not null,
  sources_seen text[] not null default '{}',
  external_id text not null,
  title text not null,
  company_name text,
  -- Type of work: broad category ("Reinigung") and precise occupation.
  category text,
  occupation text,
  location text,
  postcode text,
  lat double precision,
  lon double precision,
  -- Computed in code; null when the posting has no coordinates.
  distance_km numeric(6, 1),
  is_remote boolean not null default false,
  url text not null,
  -- EUR per hour, only when the source states it. min = max for a fixed wage.
  hourly_pay_min numeric,
  hourly_pay_max numeric,
  posted_at timestamptz,
  status text not null default 'new'
    check (status in ('new', 'saved', 'applied', 'dismissed')),
  first_seen_at timestamptz not null default now(),
  last_seen_at timestamptz not null default now(),
  unique (user_id, source, external_id)
);

-- One run = one press of the Minijob search button.
create table minijob_runs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  status text not null default 'running' check (status in ('running', 'done', 'error')),
  jobs_found int not null default 0,
  jobs_new int not null default 0,
  log text,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

alter table minijobs enable row level security;
create policy "Owner can manage their minijobs" on minijobs
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

alter table minijob_runs enable row level security;
create policy "Owner can manage their minijob runs" on minijob_runs
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Lets the run button follow progress live.
alter publication supabase_realtime add table minijob_runs;
