-- Read-only post-migration audit. Run only against the identified staging project.
-- These results do not replace direct PostgREST and Storage authorization probes.

with imt_tables(table_name) as (
  values
    ('organizations'), ('profiles'), ('imports'), ('import_records'), ('anomalies'),
    ('trace_events'), ('trace_receipts'), ('idempotency_records'),
    ('monitoring_projects'), ('monitoring_indicators'), ('monitoring_observations'),
    ('monitoring_data_sources'), ('monitoring_quality_issues')
)
select t.table_name,
       has_table_privilege('authenticated', format('imt.%I', t.table_name), 'SELECT') as authenticated_select,
       has_table_privilege('authenticated', format('imt.%I', t.table_name), 'INSERT') as authenticated_insert,
       has_table_privilege('authenticated', format('imt.%I', t.table_name), 'UPDATE') as authenticated_update,
       has_table_privilege('authenticated', format('imt.%I', t.table_name), 'DELETE') as authenticated_delete,
       has_table_privilege('service_role', format('imt.%I', t.table_name), 'INSERT') as service_role_insert
from imt_tables t
order by t.table_name;

select schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
from pg_policies
where (schemaname = 'imt' and tablename in (
  'organizations', 'profiles', 'imports', 'import_records', 'anomalies',
  'trace_events', 'trace_receipts', 'idempotency_records', 'monitoring_projects',
  'monitoring_indicators', 'monitoring_observations', 'monitoring_data_sources',
  'monitoring_quality_issues'
)) or (schemaname = 'storage' and tablename = 'objects'
      and (qual like '%imt-imports%' or with_check like '%imt-imports%'))
order by schemaname, tablename, policyname;

select c.relname as table_name, c.relrowsecurity as rls_enabled,
       c.relforcerowsecurity as rls_forced
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'imt' and c.relkind = 'r'
  and c.relname in (
    'organizations', 'profiles', 'imports', 'import_records', 'anomalies',
    'trace_events', 'trace_receipts', 'idempotency_records', 'monitoring_projects',
    'monitoring_indicators', 'monitoring_observations', 'monitoring_data_sources',
    'monitoring_quality_issues'
  )
order by c.relname;
