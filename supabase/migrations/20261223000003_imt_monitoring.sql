-- IMT Monitoring & Evaluation module: research-project monitoring tables.
-- Additive and idempotent: creates only missing objects, deletes nothing,
-- and does not alter any existing table, policy or profile.
--
-- Isolation rule (same model as the foundation migration): every row
-- carries organization_id; authenticated members can only reach rows of
-- organizations listed in imt.profiles for auth.uid() via
-- imt.is_org_member(). user_metadata is never consulted.
-- The FastAPI backend remains the primary write path (server-resolved
-- organization); these policies are defense in depth for direct access.

create table if not exists imt.monitoring_projects (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  code text check (code is null or char_length(btrim(code)) between 1 and 64),
  name text not null check (char_length(btrim(name)) between 1 and 300),
  description text,
  region text,
  start_date date,
  end_date date,
  status text not null default 'draft'
    check (status in ('draft', 'active', 'suspended', 'completed', 'closed')),
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check (end_date is null or start_date is null or end_date >= start_date),
  unique (id, organization_id),
  unique (organization_id, code)
);

create index if not exists idx_monitoring_projects_org
  on imt.monitoring_projects (organization_id);
create index if not exists idx_monitoring_projects_org_status
  on imt.monitoring_projects (organization_id, status);

create table if not exists imt.monitoring_data_sources (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  name text not null check (char_length(btrim(name)) between 1 and 300),
  method text,
  description text,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, organization_id)
);

create index if not exists idx_monitoring_data_sources_org
  on imt.monitoring_data_sources (organization_id);

create table if not exists imt.monitoring_indicators (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  project_id uuid,
  name text not null check (char_length(btrim(name)) between 1 and 300),
  description text,
  unit text,
  target_value numeric,
  actual_value numeric,
  period text,
  data_source_id uuid,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, organization_id),
  foreign key (project_id, organization_id)
    references imt.monitoring_projects (id, organization_id) on delete restrict,
  foreign key (data_source_id, organization_id)
    references imt.monitoring_data_sources (id, organization_id) on delete restrict
);

create index if not exists idx_monitoring_indicators_org
  on imt.monitoring_indicators (organization_id);
create index if not exists idx_monitoring_indicators_project
  on imt.monitoring_indicators (project_id);

create table if not exists imt.monitoring_observations (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  indicator_id uuid not null,
  period text,
  region text,
  value numeric,
  source_id uuid,
  notes text,
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, organization_id),
  foreign key (indicator_id, organization_id)
    references imt.monitoring_indicators (id, organization_id) on delete restrict,
  foreign key (source_id, organization_id)
    references imt.monitoring_data_sources (id, organization_id) on delete restrict
);

create index if not exists idx_monitoring_observations_org
  on imt.monitoring_observations (organization_id);
create index if not exists idx_monitoring_observations_indicator
  on imt.monitoring_observations (indicator_id);

create table if not exists imt.monitoring_quality_issues (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  code text not null
    check (code in (
      'missing_value', 'duplicate_observation', 'invalid_format',
      'inconsistent_value', 'achievement_over_100'
    )),
  entity_type text not null
    check (entity_type in ('project', 'indicator', 'observation', 'data_source')),
  entity_id uuid,
  detail text not null default '',
  severity text not null default 'warning'
    check (severity in ('error', 'warning', 'info')),
  status text not null default 'open'
    check (status in ('open', 'acknowledged', 'resolved')),
  is_demo boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, organization_id)
);

create index if not exists idx_monitoring_quality_org_status
  on imt.monitoring_quality_issues (organization_id, status);

-- updated_at triggers (same helper as the foundation migration)
drop trigger if exists trg_monitoring_projects_updated_at on imt.monitoring_projects;
create trigger trg_monitoring_projects_updated_at
  before update on imt.monitoring_projects
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_monitoring_data_sources_updated_at on imt.monitoring_data_sources;
create trigger trg_monitoring_data_sources_updated_at
  before update on imt.monitoring_data_sources
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_monitoring_indicators_updated_at on imt.monitoring_indicators;
create trigger trg_monitoring_indicators_updated_at
  before update on imt.monitoring_indicators
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_monitoring_observations_updated_at on imt.monitoring_observations;
create trigger trg_monitoring_observations_updated_at
  before update on imt.monitoring_observations
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_monitoring_quality_updated_at on imt.monitoring_quality_issues;
create trigger trg_monitoring_quality_updated_at
  before update on imt.monitoring_quality_issues
  for each row execute function imt.set_updated_at();

-- Grants: authenticated gets DML (RLS still applies); anon gets nothing.
-- service_role (backend only, never frontend) bypasses RLS in Supabase.
grant select, insert, update, delete on
  imt.monitoring_projects, imt.monitoring_indicators,
  imt.monitoring_observations, imt.monitoring_data_sources,
  imt.monitoring_quality_issues
to authenticated;

grant select, insert, update, delete on
  imt.monitoring_projects, imt.monitoring_indicators,
  imt.monitoring_observations, imt.monitoring_data_sources,
  imt.monitoring_quality_issues
to service_role;

revoke all on
  imt.monitoring_projects, imt.monitoring_indicators,
  imt.monitoring_observations, imt.monitoring_data_sources,
  imt.monitoring_quality_issues
from anon;

-- Row Level Security: members only, scoped by imt.is_org_member().
alter table imt.monitoring_projects enable row level security;
alter table imt.monitoring_indicators enable row level security;
alter table imt.monitoring_observations enable row level security;
alter table imt.monitoring_data_sources enable row level security;
alter table imt.monitoring_quality_issues enable row level security;

drop policy if exists monitoring_projects_member_select on imt.monitoring_projects;
create policy monitoring_projects_member_select
  on imt.monitoring_projects for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_projects_member_insert on imt.monitoring_projects;
create policy monitoring_projects_member_insert
  on imt.monitoring_projects for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_projects_member_update on imt.monitoring_projects;
create policy monitoring_projects_member_update
  on imt.monitoring_projects for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_projects_member_delete on imt.monitoring_projects;
create policy monitoring_projects_member_delete
  on imt.monitoring_projects for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_indicators_member_select on imt.monitoring_indicators;
create policy monitoring_indicators_member_select
  on imt.monitoring_indicators for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_indicators_member_insert on imt.monitoring_indicators;
create policy monitoring_indicators_member_insert
  on imt.monitoring_indicators for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_indicators_member_update on imt.monitoring_indicators;
create policy monitoring_indicators_member_update
  on imt.monitoring_indicators for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_indicators_member_delete on imt.monitoring_indicators;
create policy monitoring_indicators_member_delete
  on imt.monitoring_indicators for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_observations_member_select on imt.monitoring_observations;
create policy monitoring_observations_member_select
  on imt.monitoring_observations for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_observations_member_insert on imt.monitoring_observations;
create policy monitoring_observations_member_insert
  on imt.monitoring_observations for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_observations_member_update on imt.monitoring_observations;
create policy monitoring_observations_member_update
  on imt.monitoring_observations for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_observations_member_delete on imt.monitoring_observations;
create policy monitoring_observations_member_delete
  on imt.monitoring_observations for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_data_sources_member_select on imt.monitoring_data_sources;
create policy monitoring_data_sources_member_select
  on imt.monitoring_data_sources for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_data_sources_member_insert on imt.monitoring_data_sources;
create policy monitoring_data_sources_member_insert
  on imt.monitoring_data_sources for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_data_sources_member_update on imt.monitoring_data_sources;
create policy monitoring_data_sources_member_update
  on imt.monitoring_data_sources for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_data_sources_member_delete on imt.monitoring_data_sources;
create policy monitoring_data_sources_member_delete
  on imt.monitoring_data_sources for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_quality_member_select on imt.monitoring_quality_issues;
create policy monitoring_quality_member_select
  on imt.monitoring_quality_issues for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists monitoring_quality_member_insert on imt.monitoring_quality_issues;
create policy monitoring_quality_member_insert
  on imt.monitoring_quality_issues for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_quality_member_update on imt.monitoring_quality_issues;
create policy monitoring_quality_member_update
  on imt.monitoring_quality_issues for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists monitoring_quality_member_delete on imt.monitoring_quality_issues;
create policy monitoring_quality_member_delete
  on imt.monitoring_quality_issues for delete
  to authenticated
  using (imt.is_org_member(organization_id));
