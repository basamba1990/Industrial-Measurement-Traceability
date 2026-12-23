-- IMT P1 foundation: business schema `imt`, organizations, profiles,
-- CSV imports, records, anomalies, trace events/receipts, idempotency.
-- Idempotent and additive: creates only missing objects, deletes nothing.
-- Isolation rule: an authenticated user can only reach rows whose
-- organization_id appears in imt.profiles for auth.uid() (server-side
-- membership table). user_metadata is never consulted for authorization.

create schema if not exists imt;

revoke all on schema imt from public;
grant usage on schema imt to authenticated, service_role;

create extension if not exists pgcrypto;

-- Helper functions below reference imt.profiles, created further down.
-- Defer SQL body validation until the tables exist (session-local only).
set check_function_bodies = off;

-- ---------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------
create or replace function imt.current_org_ids()
returns setof uuid
language sql
stable
security definer
set search_path = imt, pg_temp
as $$
  select p.organization_id
  from imt.profiles p
  where p.user_id = (select auth.uid())
    and p.is_active;
$$;

create or replace function imt.is_org_member(p_org uuid)
returns boolean
language sql
stable
security definer
set search_path = imt, pg_temp
as $$
  select exists (
    select 1
    from imt.profiles p
    where p.user_id = (select auth.uid())
      and p.organization_id = p_org
      and p.is_active
  );
$$;

revoke all on function imt.current_org_ids() from public;
revoke all on function imt.is_org_member(uuid) from public;
grant execute on function imt.current_org_ids() to authenticated, service_role;
grant execute on function imt.is_org_member(uuid) to authenticated, service_role;

create or replace function imt.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

set check_function_bodies = on;

-- ---------------------------------------------------------------------
-- Organizations and profiles
-- ---------------------------------------------------------------------
create table if not exists imt.organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(btrim(name)) between 1 and 200),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists imt.profiles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  role text not null default 'member'
    check (role in ('owner', 'admin', 'member', 'viewer')),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (organization_id, user_id)
);

create index if not exists idx_profiles_user_active
  on imt.profiles (user_id) where is_active;
create index if not exists idx_profiles_org
  on imt.profiles (organization_id);

-- ---------------------------------------------------------------------
-- Imports
-- ---------------------------------------------------------------------
create table if not exists imt.imports (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  created_by uuid not null references auth.users (id) on delete restrict,
  trace_id text not null unique,
  status text not null default 'PROCESSING'
    check (status in ('PROCESSING', 'COMPLETED', 'FAILED', 'INCONCLUSIVE')),
  result_status text
    check (result_status in ('PASS', 'FAIL', 'INCONCLUSIVE', 'NOT_APPLICABLE')),
  contract_version text not null,
  source_filename text,
  source_sha256_initial char(64) check (source_sha256_initial ~ '^[0-9a-f]{64}$'),
  source_sha256_final char(64) check (source_sha256_final ~ '^[0-9a-f]{64}$'),
  source_size_bytes bigint check (source_size_bytes is null or source_size_bytes >= 0),
  row_count integer check (row_count is null or row_count >= 0),
  accepted_count integer check (accepted_count is null or accepted_count >= 0),
  rejected_count integer check (rejected_count is null or rejected_count >= 0),
  comparison_pass_count integer check (comparison_pass_count is null or comparison_pass_count >= 0),
  comparison_fail_count integer check (comparison_fail_count is null or comparison_fail_count >= 0),
  comparison_not_applicable_count integer check (comparison_not_applicable_count is null or comparison_not_applicable_count >= 0),
  report_sha256 char(64) check (report_sha256 is null or report_sha256 ~ '^[0-9a-f]{64}$'),
  storage_path text,
  spec_json jsonb not null default '{}'::jsonb,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  completed_at timestamptz,
  unique (id, organization_id)
);

create index if not exists idx_imports_org_created
  on imt.imports (organization_id, created_at desc);
create index if not exists idx_imports_org_status
  on imt.imports (organization_id, status);
create index if not exists idx_imports_created_by
  on imt.imports (created_by);

-- ---------------------------------------------------------------------
-- Import records (accepted rows only, as produced by the P0 engine)
-- ---------------------------------------------------------------------
create table if not exists imt.import_records (
  id uuid primary key default gen_random_uuid(),
  import_id uuid not null,
  organization_id uuid not null,
  row_number integer not null check (row_number >= 2),
  raw_json jsonb not null default '{}'::jsonb,
  mapped_json jsonb not null default '{}'::jsonb,
  normalized_json jsonb not null default '{}'::jsonb,
  comparison_json jsonb,
  created_at timestamptz not null default now(),
  foreign key (import_id, organization_id)
    references imt.imports (id, organization_id) on delete cascade,
  unique (import_id, row_number)
);

create index if not exists idx_import_records_org_import
  on imt.import_records (organization_id, import_id, row_number);

-- ---------------------------------------------------------------------
-- Anomalies
-- ---------------------------------------------------------------------
create table if not exists imt.anomalies (
  id uuid primary key default gen_random_uuid(),
  import_id uuid not null,
  organization_id uuid not null,
  code text not null check (char_length(btrim(code)) between 1 and 100),
  status text not null
    check (status in ('PASS', 'FAIL', 'INCONCLUSIVE', 'NOT_APPLICABLE')),
  row_number integer check (row_number is null or row_number >= 1),
  column_name text,
  detail text not null default '',
  payload_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  foreign key (import_id, organization_id)
    references imt.imports (id, organization_id) on delete cascade
);

create index if not exists idx_anomalies_org_import
  on imt.anomalies (organization_id, import_id, row_number);
create index if not exists idx_anomalies_org_status
  on imt.anomalies (organization_id, status);

-- ---------------------------------------------------------------------
-- Trace events (append-only evidence chain produced by the P0 engine)
-- ---------------------------------------------------------------------
create table if not exists imt.trace_events (
  id uuid primary key default gen_random_uuid(),
  import_id uuid not null,
  organization_id uuid not null,
  trace_id text not null,
  sequence integer not null check (sequence >= 0),
  event_type text not null check (char_length(btrim(event_type)) between 1 and 100),
  payload_json jsonb not null default '{}'::jsonb,
  occurred_at timestamptz not null,
  previous_event_hash text,
  event_hash text not null,
  created_at timestamptz not null default now(),
  foreign key (import_id, organization_id)
    references imt.imports (id, organization_id) on delete cascade,
  unique (import_id, sequence),
  unique (import_id, event_hash)
);

create index if not exists idx_trace_events_org_import_seq
  on imt.trace_events (organization_id, import_id, sequence);
create index if not exists idx_trace_events_trace
  on imt.trace_events (trace_id);

-- ---------------------------------------------------------------------
-- Trace receipts (one per import)
-- ---------------------------------------------------------------------
create table if not exists imt.trace_receipts (
  id uuid primary key default gen_random_uuid(),
  import_id uuid not null,
  organization_id uuid not null,
  trace_id text not null,
  status text not null
    check (status in ('PASS', 'FAIL', 'INCONCLUSIVE', 'NOT_APPLICABLE')),
  receipt_json jsonb not null,
  report_json jsonb,
  receipt_hash char(64) not null check (receipt_hash ~ '^[0-9a-f]{64}$'),
  event_head_hash text,
  verifiable boolean not null default false,
  created_at timestamptz not null default now(),
  foreign key (import_id, organization_id)
    references imt.imports (id, organization_id) on delete cascade,
  unique (import_id)
);

create index if not exists idx_trace_receipts_org_import
  on imt.trace_receipts (organization_id, import_id);
create index if not exists idx_trace_receipts_trace
  on imt.trace_receipts (trace_id);

-- ---------------------------------------------------------------------
-- Idempotency records (scoped per organization)
-- ---------------------------------------------------------------------
create table if not exists imt.idempotency_records (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete cascade,
  idempotency_key text not null check (char_length(idempotency_key) between 1 and 128),
  content_hash char(64) not null check (content_hash ~ '^[0-9a-f]{64}$'),
  import_id uuid,
  status text not null default 'PROCESSING'
    check (status in ('PROCESSING', 'COMPLETED', 'FAILED', 'INCONCLUSIVE')),
  response_json jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  expires_at timestamptz,
  foreign key (import_id, organization_id)
    references imt.imports (id, organization_id) on delete cascade,
  unique (organization_id, idempotency_key)
);

create index if not exists idx_idempotency_org_import
  on imt.idempotency_records (organization_id, import_id);

-- ---------------------------------------------------------------------
-- updated_at triggers
-- ---------------------------------------------------------------------
drop trigger if exists trg_organizations_updated_at on imt.organizations;
create trigger trg_organizations_updated_at
  before update on imt.organizations
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_profiles_updated_at on imt.profiles;
create trigger trg_profiles_updated_at
  before update on imt.profiles
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_imports_updated_at on imt.imports;
create trigger trg_imports_updated_at
  before update on imt.imports
  for each row execute function imt.set_updated_at();

drop trigger if exists trg_idempotency_updated_at on imt.idempotency_records;
create trigger trg_idempotency_updated_at
  before update on imt.idempotency_records
  for each row execute function imt.set_updated_at();

-- ---------------------------------------------------------------------
-- Grants: authenticated gets DML (RLS still applies); anon gets nothing.
-- service_role (backend only, never frontend) bypasses RLS in Supabase.
-- ---------------------------------------------------------------------
grant select, insert, update, delete on
  imt.organizations, imt.profiles, imt.imports, imt.import_records,
  imt.anomalies, imt.trace_events, imt.trace_receipts, imt.idempotency_records
to authenticated;

grant select, insert, update, delete on
  imt.organizations, imt.profiles, imt.imports, imt.import_records,
  imt.anomalies, imt.trace_events, imt.trace_receipts, imt.idempotency_records
to service_role;

revoke all on
  imt.organizations, imt.profiles, imt.imports, imt.import_records,
  imt.anomalies, imt.trace_events, imt.trace_receipts, imt.idempotency_records
from anon;

-- ---------------------------------------------------------------------
-- Row Level Security
-- ---------------------------------------------------------------------
alter table imt.organizations enable row level security;
alter table imt.profiles enable row level security;
alter table imt.imports enable row level security;
alter table imt.import_records enable row level security;
alter table imt.anomalies enable row level security;
alter table imt.trace_events enable row level security;
alter table imt.trace_receipts enable row level security;
alter table imt.idempotency_records enable row level security;

drop policy if exists organizations_member_select on imt.organizations;
create policy organizations_member_select
  on imt.organizations for select
  to authenticated
  using (id in (select imt.current_org_ids()));

drop policy if exists profiles_member_select on imt.profiles;
create policy profiles_member_select
  on imt.profiles for select
  to authenticated
  using (
    user_id = (select auth.uid())
    or organization_id in (select imt.current_org_ids())
  );

drop policy if exists profiles_member_update on imt.profiles;
create policy profiles_member_update
  on imt.profiles for update
  to authenticated
  using (
    user_id = (select auth.uid())
    or organization_id in (select imt.current_org_ids())
  )
  with check (
    user_id = (select auth.uid())
    or organization_id in (select imt.current_org_ids())
  );

-- No INSERT/DELETE policies for authenticated on profiles/organizations:
-- membership provisioning is a backend (service_role) operation only.

drop policy if exists imports_member_select on imt.imports;
create policy imports_member_select
  on imt.imports for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists imports_member_insert on imt.imports;
create policy imports_member_insert
  on imt.imports for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists imports_member_update on imt.imports;
create policy imports_member_update
  on imt.imports for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists imports_member_delete on imt.imports;
create policy imports_member_delete
  on imt.imports for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists import_records_member_select on imt.import_records;
create policy import_records_member_select
  on imt.import_records for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists import_records_member_insert on imt.import_records;
create policy import_records_member_insert
  on imt.import_records for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists import_records_member_update on imt.import_records;
create policy import_records_member_update
  on imt.import_records for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists import_records_member_delete on imt.import_records;
create policy import_records_member_delete
  on imt.import_records for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists anomalies_member_select on imt.anomalies;
create policy anomalies_member_select
  on imt.anomalies for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists anomalies_member_insert on imt.anomalies;
create policy anomalies_member_insert
  on imt.anomalies for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists anomalies_member_update on imt.anomalies;
create policy anomalies_member_update
  on imt.anomalies for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists anomalies_member_delete on imt.anomalies;
create policy anomalies_member_delete
  on imt.anomalies for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists trace_events_member_select on imt.trace_events;
create policy trace_events_member_select
  on imt.trace_events for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists trace_events_member_insert on imt.trace_events;
create policy trace_events_member_insert
  on imt.trace_events for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists trace_events_member_update on imt.trace_events;
create policy trace_events_member_update
  on imt.trace_events for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists trace_events_member_delete on imt.trace_events;
create policy trace_events_member_delete
  on imt.trace_events for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists trace_receipts_member_select on imt.trace_receipts;
create policy trace_receipts_member_select
  on imt.trace_receipts for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists trace_receipts_member_insert on imt.trace_receipts;
create policy trace_receipts_member_insert
  on imt.trace_receipts for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists trace_receipts_member_update on imt.trace_receipts;
create policy trace_receipts_member_update
  on imt.trace_receipts for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists trace_receipts_member_delete on imt.trace_receipts;
create policy trace_receipts_member_delete
  on imt.trace_receipts for delete
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists idempotency_member_select on imt.idempotency_records;
create policy idempotency_member_select
  on imt.idempotency_records for select
  to authenticated
  using (imt.is_org_member(organization_id));

drop policy if exists idempotency_member_insert on imt.idempotency_records;
create policy idempotency_member_insert
  on imt.idempotency_records for insert
  to authenticated
  with check (imt.is_org_member(organization_id));

drop policy if exists idempotency_member_update on imt.idempotency_records;
create policy idempotency_member_update
  on imt.idempotency_records for update
  to authenticated
  using (imt.is_org_member(organization_id))
  with check (imt.is_org_member(organization_id));

drop policy if exists idempotency_member_delete on imt.idempotency_records;
create policy idempotency_member_delete
  on imt.idempotency_records for delete
  to authenticated
  using (imt.is_org_member(organization_id));
