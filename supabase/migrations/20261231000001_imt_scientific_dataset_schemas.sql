-- IMT scientific dataset schemas: immutable, project-scoped versions and import provenance.
-- Additive only. Existing imports remain valid with all scientific link columns NULL.
-- Application writes go through the authenticated FastAPI backend; direct client DML
-- stays revoked by 20261227000002_imt_revoke_authenticated_dml.sql.

create table if not exists imt.scientific_dataset_schemas (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references imt.organizations (id) on delete restrict,
  project_id uuid not null,
  schema_id text not null check (schema_id ~ '^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$'),
  version text not null check (version ~ '^[0-9]+\.[0-9]+\.[0-9]+$'),
  discipline_id text not null check (discipline_id ~ '^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$'),
  title text not null check (char_length(btrim(title)) between 1 and 200),
  contract_version text not null check (contract_version = 'imt-scientific-dataset.v1'),
  schema_sha256 char(64) not null check (schema_sha256 ~ '^[0-9a-f]{64}$'),
  schema_json jsonb not null check (jsonb_typeof(schema_json) = 'object' and octet_length(schema_json::text) <= 1000000),
  created_by uuid not null references auth.users (id) on delete restrict,
  created_at timestamptz not null default now(),
  foreign key (project_id, organization_id)
    references imt.monitoring_projects (id, organization_id) on delete restrict,
  unique (organization_id, project_id, schema_id, version),
  unique (id, organization_id, project_id, version, schema_sha256)
);

create index if not exists idx_scientific_dataset_schemas_org_project
  on imt.scientific_dataset_schemas (organization_id, project_id, created_at desc);

-- The schema version and content are immutable. A changed definition must be
-- registered under a new semantic version, never updated in place.
create or replace function imt.reject_scientific_schema_mutation()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  raise exception 'scientific schema versions are immutable; create a new version'
    using errcode = '55000';
end;
$$;

drop trigger if exists trg_scientific_dataset_schemas_immutable on imt.scientific_dataset_schemas;
create trigger trg_scientific_dataset_schemas_immutable
  before update or delete on imt.scientific_dataset_schemas
  for each row execute function imt.reject_scientific_schema_mutation();

-- Link a new import to exactly one project/version/content digest, or leave
-- all four fields NULL for a historical/generic import.
alter table imt.imports add column if not exists scientific_project_id uuid;
alter table imt.imports add column if not exists scientific_schema_id uuid;
alter table imt.imports add column if not exists scientific_schema_version text;
alter table imt.imports add column if not exists scientific_schema_sha256 char(64);

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'imt.imports'::regclass
      and conname = 'imports_scientific_link_all_or_none'
  ) then
    alter table imt.imports add constraint imports_scientific_link_all_or_none
      check (
        (scientific_project_id is null and scientific_schema_id is null
          and scientific_schema_version is null and scientific_schema_sha256 is null)
        or
        (scientific_project_id is not null and scientific_schema_id is not null
          and scientific_schema_version is not null and scientific_schema_sha256 is not null)
      );
  end if;
  if not exists (
    select 1 from pg_constraint
    where conrelid = 'imt.imports'::regclass
      and conname = 'imports_scientific_schema_same_tenant_project_version'
  ) then
    alter table imt.imports add constraint imports_scientific_schema_same_tenant_project_version
      foreign key (
        scientific_schema_id, organization_id, scientific_project_id,
        scientific_schema_version, scientific_schema_sha256
      ) references imt.scientific_dataset_schemas (
        id, organization_id, project_id, version, schema_sha256
      ) on delete restrict;
  end if;
end;
$$;

create index if not exists idx_imports_org_scientific_project
  on imt.imports (organization_id, scientific_project_id, scientific_schema_id)
  where scientific_schema_id is not null;

-- Import provenance cannot be attached, removed, or relinked after creation.
create or replace function imt.reject_import_scientific_relink()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  if row(new.scientific_project_id, new.scientific_schema_id,
         new.scientific_schema_version, new.scientific_schema_sha256)
     is distinct from
     row(old.scientific_project_id, old.scientific_schema_id,
         old.scientific_schema_version, old.scientific_schema_sha256) then
    raise exception 'scientific import provenance is immutable'
      using errcode = '55000';
  end if;
  return new;
end;
$$;

drop trigger if exists trg_imports_scientific_link_immutable on imt.imports;
create trigger trg_imports_scientific_link_immutable
  before update of scientific_project_id, scientific_schema_id,
    scientific_schema_version, scientific_schema_sha256 on imt.imports
  for each row execute function imt.reject_import_scientific_relink();

-- Read-only member access is tenant-scoped; writes remain backend-only.
alter table imt.scientific_dataset_schemas enable row level security;
drop policy if exists scientific_dataset_schemas_member_select on imt.scientific_dataset_schemas;
create policy scientific_dataset_schemas_member_select
  on imt.scientific_dataset_schemas for select to authenticated
  using (imt.is_org_member(organization_id));

grant select on imt.scientific_dataset_schemas to authenticated;
grant select, insert, update, delete on imt.scientific_dataset_schemas to service_role;
revoke all on imt.scientific_dataset_schemas from anon;

grant select, insert, update, delete on imt.imports to service_role;
revoke insert, update, delete on imt.imports from authenticated;
