-- IMT protocols and experiments: Organisation -> Project -> Protocol ->
-- Experiment -> Scientific schema -> Dataset import.
-- Additive only. Historical imports stay valid with experiment columns NULL.
-- Application writes go through the authenticated FastAPI backend; direct
-- client DML stays revoked by 20261227000002_imt_revoke_authenticated_dml.sql.
--
-- Composite FKs use PostgreSQL MATCH SIMPLE (the default): if ANY referenced
-- column is NULL the FK check is skipped entirely. Every nullable composite
-- reference below is therefore paired with an all-or-none CHECK constraint so
-- a partial link cannot silently bypass the foreign key.

-- ---------------------------------------------------------------------------
-- A. imt.protocols: versioned, immutable protocol definitions per project.
-- ---------------------------------------------------------------------------
create table if not exists imt.protocols (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  project_id uuid not null,
  code text not null check (code ~ '^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$'),
  version text not null check (version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
  title text not null check (char_length(btrim(title)) between 1 and 200),
  description text check (description is null or char_length(description) <= 2000),
  contract_version text not null check (contract_version = 'imt-protocol.v1'),
  protocol_sha256 char(64) not null check (protocol_sha256 ~ '^[0-9a-f]{64}$'),
  protocol_json jsonb not null check (jsonb_typeof(protocol_json) = 'object' and octet_length(protocol_json::text) <= 1000000),
  status text not null default 'draft'
    check (status in ('draft', 'active', 'suspended', 'completed', 'closed')),
  created_by uuid not null references auth.users (id) on delete restrict,
  created_at timestamptz not null default now(),
  foreign key (project_id, organization_id)
    references imt.monitoring_projects (id, organization_id) on delete restrict,
  unique (organization_id, project_id, code, version),
  unique (id, organization_id, project_id, version),
  unique (id, organization_id, project_id)
);

create index if not exists idx_protocols_org_project
  on imt.protocols (organization_id, project_id, created_at desc);

-- A protocol version is immutable. Changed content requires a new version.
create or replace function imt.reject_protocol_mutation()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  raise exception 'protocol versions are immutable; create a new version'
    using errcode = '55000';
end;
$$;

drop trigger if exists trg_protocols_immutable on imt.protocols;
create trigger trg_protocols_immutable
  before update or delete on imt.protocols
  for each row execute function imt.reject_protocol_mutation();

-- ---------------------------------------------------------------------------
-- B. imt.experiments: one experiment runs exactly one protocol version,
--    optionally bound to exactly one scientific schema version.
--    project_id is stored directly so composite FKs can guarantee that the
--    protocol and the scientific schema belong to the experiment's project.
-- ---------------------------------------------------------------------------
create table if not exists imt.experiments (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  project_id uuid not null,
  protocol_id uuid not null,
  protocol_version text not null check (protocol_version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
  scientific_schema_id uuid,
  scientific_schema_version text check (scientific_schema_version is null or scientific_schema_version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
  scientific_schema_sha256 char(64) check (scientific_schema_sha256 is null or scientific_schema_sha256 ~ '^[0-9a-f]{64}$'),
  code text not null check (char_length(btrim(code)) between 1 and 64),
  title text not null check (char_length(btrim(title)) between 1 and 200),
  status text not null default 'planned'
    check (status in ('planned', 'running', 'completed', 'suspended', 'cancelled')),
  started_on date,
  ended_on date,
  created_by uuid not null references auth.users (id) on delete restrict,
  created_at timestamptz not null default now(),
  check (ended_on is null or started_on is null or ended_on >= started_on),
  check (
    (scientific_schema_id is null and scientific_schema_version is null and scientific_schema_sha256 is null)
    or
    (scientific_schema_id is not null and scientific_schema_version is not null and scientific_schema_sha256 is not null)
  ),
  foreign key (project_id, organization_id)
    references imt.monitoring_projects (id, organization_id) on delete restrict,
  foreign key (protocol_id, organization_id, project_id, protocol_version)
    references imt.protocols (id, organization_id, project_id, version) on delete restrict,
  foreign key (scientific_schema_id, organization_id, project_id, scientific_schema_version, scientific_schema_sha256)
    references imt.scientific_dataset_schemas (id, organization_id, project_id, version, schema_sha256) on delete restrict,
  unique (organization_id, project_id, code),
  unique (id, organization_id, protocol_id)
);

create index if not exists idx_experiments_org_project
  on imt.experiments (organization_id, project_id, created_at desc);
create index if not exists idx_experiments_org_protocol
  on imt.experiments (organization_id, protocol_id, protocol_version);

-- The experiment's protocol/schema binding cannot be re-pointed after creation.
create or replace function imt.reject_experiment_relink()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  if row(new.project_id, new.protocol_id, new.protocol_version,
         new.scientific_schema_id, new.scientific_schema_version, new.scientific_schema_sha256)
     is distinct from
     row(old.project_id, old.protocol_id, old.protocol_version,
         old.scientific_schema_id, old.scientific_schema_version, old.scientific_schema_sha256) then
    raise exception 'experiment protocol/schema binding is immutable'
      using errcode = '55000';
  end if;
  return new;
end;
$$;

drop trigger if exists trg_experiments_binding_immutable on imt.experiments;
create trigger trg_experiments_binding_immutable
  before update of project_id, protocol_id, protocol_version,
    scientific_schema_id, scientific_schema_version, scientific_schema_sha256
  on imt.experiments
  for each row execute function imt.reject_experiment_relink();

-- ---------------------------------------------------------------------------
-- C. imt.imports: optional experiment/protocol provenance.
--    The scientific link columns keep their existing all-or-none + FK rules.
--    New guarantee: when experiment_id is present, protocol_id must be
--    present and the (experiment, protocol, schema...) tuple must match the
--    experiment row itself, enforced by composite FKs to the experiment's
--    reference keys. CHECK constraints close the MATCH SIMPLE NULL bypass:
--    without them a partial NULL link would skip every FK check.
-- ---------------------------------------------------------------------------
alter table imt.imports add column if not exists experiment_id uuid;
alter table imt.imports add column if not exists protocol_id uuid;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'imt.imports'::regclass
      and conname = 'imports_experiment_link_all_or_none'
  ) then
    alter table imt.imports add constraint imports_experiment_link_all_or_none
      check (
        (experiment_id is null and protocol_id is null)
        or
        (experiment_id is not null and protocol_id is not null)
      );
  end if;
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'imt.imports'::regclass
      and conname = 'imports_experiment_protocol_same_tenant'
  ) then
    alter table imt.imports add constraint imports_experiment_protocol_same_tenant
      foreign key (experiment_id, organization_id, protocol_id)
      references imt.experiments (id, organization_id, protocol_id) on delete restrict;
  end if;
end;
$$;

-- An import linked to an experiment must carry a complete scientific link.
-- Without this CHECK, NULL scientific columns would dodge every schema
-- control (MATCH SIMPLE) even though an experiment link is present. The
-- trigger below then requires that link to be exactly the experiment's
-- schema when the experiment itself is bound to one. A pure composite FK
-- cannot express this: experiments may legitimately have NO schema
-- (nullable columns), and NULLs are distinct in unique indexes, so such a
-- row is not FK-referenceable under MATCH SIMPLE.
do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'imt.imports'::regclass
      and conname = 'imports_experiment_requires_scientific_link'
  ) then
    alter table imt.imports add constraint imports_experiment_requires_scientific_link
      check (
        experiment_id is null
        or (
          scientific_project_id is not null
          and scientific_schema_id is not null
          and scientific_schema_version is not null
          and scientific_schema_sha256 is not null
        )
      );
  end if;
end;
$$;

create or replace function imt.enforce_import_experiment_schema()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
declare
  exp record;
begin
  if new.experiment_id is null then
    return new;
  end if;
  select scientific_schema_id, scientific_schema_version, scientific_schema_sha256, project_id
    into exp
    from imt.experiments
   where id = new.experiment_id
     and organization_id = new.organization_id;
  if exp is null then
    return new;
  end if;
  if exp.scientific_schema_id is not null then
    if new.scientific_schema_id is distinct from exp.scientific_schema_id
       or new.scientific_schema_version is distinct from exp.scientific_schema_version
       or new.scientific_schema_sha256 is distinct from exp.scientific_schema_sha256
       or new.scientific_project_id is distinct from exp.project_id then
      raise exception 'import scientific schema does not match its experiment schema'
        using errcode = '23503';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists trg_imports_experiment_schema_consistent on imt.imports;
create trigger trg_imports_experiment_schema_consistent
  before insert or update of experiment_id, protocol_id,
    scientific_project_id, scientific_schema_id,
    scientific_schema_version, scientific_schema_sha256
  on imt.imports
  for each row execute function imt.enforce_import_experiment_schema();

create index if not exists idx_imports_org_experiment
  on imt.imports (organization_id, experiment_id, protocol_id)
  where experiment_id is not null;

-- Import experiment/protocol provenance cannot be attached, removed, or
-- re-pointed after creation.
create or replace function imt.reject_import_experiment_relink()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  if row(new.experiment_id, new.protocol_id)
     is distinct from
     row(old.experiment_id, old.protocol_id) then
    raise exception 'import experiment provenance is immutable'
      using errcode = '55000';
  end if;
  return new;
end;
$$;

drop trigger if exists trg_imports_experiment_link_immutable on imt.imports;
create trigger trg_imports_experiment_link_immutable
  before update of experiment_id, protocol_id on imt.imports
  for each row execute function imt.reject_import_experiment_relink();

-- ---------------------------------------------------------------------------
-- RLS and grants: member read only; writes stay backend (service_role) only.
-- ---------------------------------------------------------------------------
alter table imt.protocols enable row level security;
drop policy if exists protocols_member_select on imt.protocols;
create policy protocols_member_select
  on imt.protocols for select to authenticated
  using (imt.is_org_member(organization_id));

alter table imt.experiments enable row level security;
drop policy if exists experiments_member_select on imt.experiments;
create policy experiments_member_select
  on imt.experiments for select to authenticated
  using (imt.is_org_member(organization_id));

grant select on imt.protocols to authenticated;
grant select, insert, update, delete on imt.protocols to service_role;
revoke all on imt.protocols from anon;

grant select on imt.experiments to authenticated;
grant select, insert, update, delete on imt.experiments to service_role;
revoke all on imt.experiments from anon;

grant select, insert, update, delete on imt.imports to service_role;
revoke insert, update, delete on imt.imports from authenticated;
