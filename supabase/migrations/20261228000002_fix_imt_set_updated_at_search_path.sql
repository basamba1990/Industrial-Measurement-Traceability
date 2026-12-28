-- Fix the mutable search_path warning on the IMT timestamp trigger helper.
-- No behavior change: the function references only the caller's NEW row.
create or replace function imt.set_updated_at()
returns trigger
language plpgsql
set search_path = imt, pg_temp
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;
