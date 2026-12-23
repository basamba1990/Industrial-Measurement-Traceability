-- IMT P1 Storage: private bucket `imt-imports` for source CSVs and reports.
-- Object path convention: <organization_id>/<import_id>/<filename>
-- Access is granted only when the first path segment is an organization
-- the authenticated user actively belongs to (imt.profiles via auth.uid()).
-- The bucket is never public; short-lived signed URLs are issued by the
-- backend only (service_role key stays server-side).

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'imt-imports',
  'imt-imports',
  false,
  26214400,
  array['text/csv', 'text/plain', 'application/json', 'text/markdown']
)
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists imt_imports_member_select on storage.objects;
create policy imt_imports_member_select
  on storage.objects for select
  to authenticated
  using (
    bucket_id = 'imt-imports'
    and (storage.foldername(name))[1] in (
      select current_org_ids::text from imt.current_org_ids()
    )
  );

drop policy if exists imt_imports_member_insert on storage.objects;
create policy imt_imports_member_insert
  on storage.objects for insert
  to authenticated
  with check (
    bucket_id = 'imt-imports'
    and (storage.foldername(name))[1] in (
      select current_org_ids::text from imt.current_org_ids()
    )
  );

drop policy if exists imt_imports_member_update on storage.objects;
create policy imt_imports_member_update
  on storage.objects for update
  to authenticated
  using (
    bucket_id = 'imt-imports'
    and (storage.foldername(name))[1] in (
      select current_org_ids::text from imt.current_org_ids()
    )
  )
  with check (
    bucket_id = 'imt-imports'
    and (storage.foldername(name))[1] in (
      select current_org_ids::text from imt.current_org_ids()
    )
  );

drop policy if exists imt_imports_member_delete on storage.objects;
create policy imt_imports_member_delete
  on storage.objects for delete
  to authenticated
  using (
    bucket_id = 'imt-imports'
    and (storage.foldername(name))[1] in (
      select current_org_ids::text from imt.current_org_ids()
    )
  );
