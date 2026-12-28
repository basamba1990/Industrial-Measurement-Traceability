-- Additive onboarding workflow schema. No membership table: imt.profiles remains authoritative.
alter table imt.organizations
  add column if not exists short_name text,
  add column if not exists organization_type text,
  add column if not exists country text,
  add column if not exists city text,
  add column if not exists address text,
  add column if not exists industry text,
  add column if not exists website text,
  add column if not exists professional_email text;

create table if not exists imt.organization_approvers (
  user_id uuid primary key references auth.users(id) on delete restrict,
  provisioned_at timestamptz not null default now(),
  provisioned_by text not null default 'operator'
);

create table if not exists imt.organization_requests (
  id uuid primary key default gen_random_uuid(), requester_user_id uuid not null references auth.users(id) on delete restrict,
  name text not null check (char_length(btrim(name)) between 1 and 200), status text not null default 'pending'
    check (status in ('pending','approved','rejected','cancelled')),
  short_name text, organization_type text not null, country text not null, city text not null,
  address text, industry text not null, website text, professional_email text not null,
  requester_name text not null, requester_title text not null, reason text,
  decision_reason text check (decision_reason is null or char_length(decision_reason)<=300), organization_id uuid references imt.organizations(id) on delete restrict,
  decided_by uuid references auth.users(id) on delete restrict, created_at timestamptz not null default now(), decided_at timestamptz,
  check ((status='approved') = (organization_id is not null))
);
create index if not exists organization_requests_mine_idx on imt.organization_requests(requester_user_id,created_at desc);
create unique index if not exists organization_requests_one_pending_idx on imt.organization_requests(requester_user_id) where status='pending';

create table if not exists imt.membership_requests (
  id uuid primary key default gen_random_uuid(), organization_id uuid not null references imt.organizations(id) on delete restrict,
  requester_user_id uuid not null references auth.users(id) on delete restrict, relationship text not null default '' check (char_length(relationship)<=200),
  status text not null default 'pending' check (status in ('pending','approved','rejected','cancelled')),
  decided_by uuid references auth.users(id) on delete restrict, created_at timestamptz not null default now(), decided_at timestamptz
);
create unique index if not exists membership_requests_one_pending_idx on imt.membership_requests(organization_id,requester_user_id) where status='pending';

create table if not exists imt.organization_invitations (
  id uuid primary key default gen_random_uuid(), organization_id uuid not null references imt.organizations(id) on delete restrict,
  invited_email text not null check (invited_email=lower(btrim(invited_email)) and char_length(invited_email)<=320),
  role text not null check (role in ('member','viewer')), token_hash char(64) not null unique check(token_hash ~ '^[0-9a-f]{64}$'),
  status text not null default 'pending' check(status in ('pending','accepted','revoked','expired')),
  created_by uuid not null references auth.users(id) on delete restrict, accepted_by uuid references auth.users(id) on delete restrict,
  created_at timestamptz not null default now(), expires_at timestamptz not null, accepted_at timestamptz,
  check(expires_at>created_at)
);
create index if not exists organization_invitations_active_idx on imt.organization_invitations(organization_id,status,expires_at);

create table if not exists imt.audit_events (
  id bigint generated always as identity primary key, organization_id uuid references imt.organizations(id) on delete restrict,
  actor_user_id uuid references auth.users(id) on delete restrict, action text not null check(char_length(action) between 1 and 100),
  target_type text not null check(char_length(target_type)<=60), target_id text check(target_id is null or char_length(target_id)<=200),
  result text not null default 'success' check(char_length(result)<=40), metadata jsonb not null default '{}'::jsonb,
  correlation_id text, created_at timestamptz not null default now(),
  check (octet_length(metadata::text)<=4096)
);
create index if not exists audit_events_org_created_idx on imt.audit_events(organization_id,created_at desc,id desc);

create table if not exists imt.outbox_events (
  id bigint generated always as identity primary key, event_type text not null check(char_length(event_type)<=100),
  organization_id uuid references imt.organizations(id) on delete restrict, aggregate_id uuid,
  payload jsonb not null check(octet_length(payload::text)<=8192), status text not null default 'pending'
    check(status in ('pending','processing','sent','failed')), attempts integer not null default 0 check(attempts>=0),
  created_at timestamptz not null default now(), available_at timestamptz not null default now(), processed_at timestamptz,
  last_error text check(last_error is null or char_length(last_error)<=300)
);
create index if not exists outbox_pending_idx on imt.outbox_events(available_at,id) where status in ('pending','failed');

-- No direct client writes to workflow, principal, audit or outbox data.
alter table imt.organization_approvers enable row level security;
alter table imt.organization_requests enable row level security;
alter table imt.membership_requests enable row level security;
alter table imt.organization_invitations enable row level security;
alter table imt.audit_events enable row level security;
alter table imt.outbox_events enable row level security;
revoke all on imt.organization_approvers, imt.organization_requests, imt.membership_requests,
  imt.organization_invitations, imt.audit_events, imt.outbox_events from public, anon, authenticated;
grant select, insert, update, delete on imt.organization_approvers, imt.organization_requests,
  imt.membership_requests, imt.organization_invitations, imt.outbox_events to service_role;
grant select, insert on imt.audit_events to service_role;
grant usage, select on sequence imt.audit_events_id_seq, imt.outbox_events_id_seq to service_role;

create or replace function imt.reject_audit_mutation() returns trigger language plpgsql
set search_path=imt,pg_temp as $$ begin raise exception 'audit_events is append-only'; end $$;
revoke all on function imt.reject_audit_mutation() from public,anon,authenticated;
drop trigger if exists audit_events_no_update_delete on imt.audit_events;
create trigger audit_events_no_update_delete before update or delete on imt.audit_events
for each row execute function imt.reject_audit_mutation();
