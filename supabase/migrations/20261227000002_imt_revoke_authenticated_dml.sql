-- IMT tenant RBAC: direct authenticated PostgREST DML is not the application write path.
-- The API backend writes using service_role; authenticated users retain reads subject
-- to the existing tenant-scoped RLS policies. Apply only after staging validation.

revoke insert, update, delete on
  imt.organizations, imt.profiles, imt.imports, imt.import_records,
  imt.anomalies, imt.trace_events, imt.trace_receipts, imt.idempotency_records,
  imt.monitoring_projects, imt.monitoring_indicators,
  imt.monitoring_observations, imt.monitoring_data_sources,
  imt.monitoring_quality_issues
from authenticated;

-- Keep the backend's existing elevated path explicit; never expose its key to clients.
grant select, insert, update, delete on
  imt.organizations, imt.profiles, imt.imports, imt.import_records,
  imt.anomalies, imt.trace_events, imt.trace_receipts, imt.idempotency_records,
  imt.monitoring_projects, imt.monitoring_indicators,
  imt.monitoring_observations, imt.monitoring_data_sources,
  imt.monitoring_quality_issues
to service_role;

-- Object writes to imt-imports are backend-only. Restrictive policies ensure
-- these rules compose as a denial even if another permissive Storage policy exists.
drop policy if exists imt_imports_member_insert on storage.objects;
drop policy if exists imt_imports_member_update on storage.objects;
drop policy if exists imt_imports_member_delete on storage.objects;

drop policy if exists imt_imports_authenticated_deny_insert on storage.objects;
create policy imt_imports_authenticated_deny_insert
  on storage.objects as restrictive for insert to authenticated
  with check (bucket_id <> 'imt-imports');

drop policy if exists imt_imports_authenticated_deny_update on storage.objects;
create policy imt_imports_authenticated_deny_update
  on storage.objects as restrictive for update to authenticated
  using (bucket_id <> 'imt-imports')
  with check (bucket_id <> 'imt-imports');

drop policy if exists imt_imports_authenticated_deny_delete on storage.objects;
create policy imt_imports_authenticated_deny_delete
  on storage.objects as restrictive for delete to authenticated
  using (bucket_id <> 'imt-imports');
