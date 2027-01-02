#!/usr/bin/env python3
"""Apply the IMT migration history to a disposable local PostgreSQL database.

Run from the repository root on a sandbox/test machine with PostgreSQL and
sudo access: python scripts/validate_scientific_schema_migration_local.py
This script never reads a remote URL and drops only the uniquely named local DB
it creates. It provisions no data outside that disposable database.

In CI (or any TCP-reachable test PostgreSQL), set PGHOST/PGPORT/PGUSER and
PGPASSWORD instead: the script then connects with plain `psql` and honours
those variables. Without PGHOST it keeps the local `sudo -u postgres` mode.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "supabase" / "migrations"
DB_NAME = f"imt_scientific_accept_{os.getpid()}"
USE_TCP = bool(os.environ.get("PGHOST"))


def _psql_command(*, database: str, tuples: bool = False) -> list[str]:
    if USE_TCP:
        command = ["psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", database]
    else:
        command = ["sudo", "-u", "postgres", "psql", "-X", "-v", "ON_ERROR_STOP=1", "-d", database]
    if tuples:
        command.append("-At")
    return command


def psql(sql: str, *, database: str = DB_NAME, tuples: bool = False) -> str:
    command = _psql_command(database=database, tuples=tuples)
    command.extend(["-c", sql])
    result = subprocess.run(command, check=False, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"psql exited with {result.returncode}")
    return result.stdout.strip()


def expect_sqlstate(sql: str, state: str) -> None:
    block = f"""
DO $$
BEGIN
  BEGIN
    {sql};
    RAISE EXCEPTION 'expected SQLSTATE {state} was not raised';
  EXCEPTION WHEN SQLSTATE '{state}' THEN
    NULL;
  END;
END $$;
"""
    psql(block)


def main() -> int:
    subprocess.run(["pg_isready"], check=True, stdout=subprocess.DEVNULL)
    psql("""
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticated') THEN CREATE ROLE authenticated NOLOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='service_role') THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF;
END $$;
""", database="postgres")
    psql(f'CREATE DATABASE "{DB_NAME}"', database="postgres")
    try:
        psql("""
CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY);
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('request.jwt.claim.sub', true), '')::uuid
$$;
CREATE SCHEMA storage;
CREATE TABLE storage.buckets (
  id text PRIMARY KEY, name text NOT NULL, public boolean NOT NULL DEFAULT false,
  file_size_limit bigint, allowed_mime_types text[]
);
CREATE TABLE storage.objects (id uuid PRIMARY KEY, bucket_id text NOT NULL, name text NOT NULL);
CREATE FUNCTION storage.foldername(text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
  SELECT string_to_array(trim(both '/' from $1), '/')
$$;
""")

        applied = []
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            subprocess.run(
                _psql_command(database=DB_NAME),
                check=True,
                stdout=subprocess.DEVNULL,
                input=migration.read_text(encoding="utf-8"),
                text=True,
            )
            applied.append(migration.name)

        org_a, org_b = str(uuid.uuid4()), str(uuid.uuid4())
        user_a, user_b = str(uuid.uuid4()), str(uuid.uuid4())
        project_a, project_b = str(uuid.uuid4()), str(uuid.uuid4())
        schema_a, schema_b = str(uuid.uuid4()), str(uuid.uuid4())
        import_legacy, import_linked = str(uuid.uuid4()), str(uuid.uuid4())
        digest_a, digest_b = "a" * 64, "b" * 64
        psql(f"""
INSERT INTO auth.users (id) VALUES ('{user_a}'), ('{user_b}');
INSERT INTO imt.organizations (id, name) VALUES ('{org_a}', 'Test organisation A'), ('{org_b}', 'Test organisation B');
INSERT INTO imt.profiles (user_id, organization_id, role) VALUES
 ('{user_a}', '{org_a}', 'owner'), ('{user_b}', '{org_b}', 'owner');
INSERT INTO imt.monitoring_projects (id, organization_id, name, status) VALUES
 ('{project_a}', '{org_a}', 'Projet scientifique A', 'active'),
 ('{project_b}', '{org_b}', 'Projet scientifique B', 'active');
INSERT INTO imt.imports (id, organization_id, created_by, trace_id, contract_version)
 VALUES ('{import_legacy}', '{org_a}', '{user_a}', 'csv:legacy-{os.getpid()}', 'imt-csv-import.v1');
INSERT INTO imt.scientific_dataset_schemas
 (id, organization_id, project_id, schema_id, version, discipline_id, title,
  contract_version, schema_sha256, schema_json, created_by)
VALUES
 ('{schema_a}', '{org_a}', '{project_a}', 'mil.crop-trial', '1.0.0', 'agronomy',
  'Mil A', 'imt-scientific-dataset.v1', '{digest_a}', '{{"version":"1.0.0"}}'::jsonb, '{user_a}'),
 ('{schema_b}', '{org_b}', '{project_b}', 'mil.crop-trial', '1.0.0', 'agronomy',
  'Mil B', 'imt-scientific-dataset.v1', '{digest_b}', '{{"version":"1.0.0"}}'::jsonb, '{user_b}');
INSERT INTO imt.imports
 (id, organization_id, created_by, trace_id, contract_version,
  scientific_project_id, scientific_schema_id, scientific_schema_version, scientific_schema_sha256)
VALUES ('{import_linked}', '{org_a}', '{user_a}', 'csv:linked-{os.getpid()}', 'imt-csv-import.v1',
 '{project_a}', '{schema_a}', '1.0.0', '{digest_a}');
""")

        # Previously recorded imports remain present and unlinked.
        assert psql(f"SELECT count(*) FROM imt.imports WHERE id='{import_legacy}' AND scientific_schema_id IS NULL", tuples=True) == "1"
        assert psql(f"SELECT count(*) FROM imt.imports WHERE id='{import_linked}' AND scientific_schema_id='{schema_a}'", tuples=True) == "1"

        expect_sqlstate(
            f"INSERT INTO imt.scientific_dataset_schemas (organization_id, project_id, schema_id, version, discipline_id, title, contract_version, schema_sha256, schema_json, created_by) VALUES ('{org_b}', '{project_a}', 'foreign.project', '1.0.0', 'agronomy', 'Foreign', 'imt-scientific-dataset.v1', '{'c' * 64}', '{{}}'::jsonb, '{user_b}')",
            "23503",
        )
        expect_sqlstate(
            f"INSERT INTO imt.scientific_dataset_schemas (organization_id, project_id, schema_id, version, discipline_id, title, contract_version, schema_sha256, schema_json, created_by) VALUES ('{org_a}', '{project_a}', 'mil.crop-trial', '1.0.0', 'agronomy', 'Duplicate', 'imt-scientific-dataset.v1', '{'d' * 64}', '{{}}'::jsonb, '{user_a}')",
            "23505",
        )
        expect_sqlstate(f"UPDATE imt.scientific_dataset_schemas SET title='tampered' WHERE id='{schema_a}'", "55000")
        expect_sqlstate(
            f"UPDATE imt.imports SET scientific_schema_version='9.9.9' WHERE id='{import_linked}'",
            "55000",
        )
        expect_sqlstate(
            f"INSERT INTO imt.imports (organization_id, created_by, trace_id, contract_version, scientific_project_id, scientific_schema_id, scientific_schema_version, scientific_schema_sha256) VALUES ('{org_b}', '{user_b}', 'csv:cross-{os.getpid()}', 'imt-csv-import.v1', '{project_b}', '{schema_a}', '1.0.0', '{digest_a}')",
            "23503",
        )

        # RLS permits each authenticated user to see only their own tenant's schema.
        count_a = psql(
            f"BEGIN; SET LOCAL ROLE authenticated; SET LOCAL request.jwt.claim.sub='{user_a}'; SELECT count(*) FROM imt.scientific_dataset_schemas; COMMIT;",
            tuples=True,
        ).splitlines()
        count_a = next(line for line in count_a if line.isdigit())
        count_b = psql(
            f"BEGIN; SET LOCAL ROLE authenticated; SET LOCAL request.jwt.claim.sub='{user_b}'; SELECT count(*) FROM imt.scientific_dataset_schemas; COMMIT;",
            tuples=True,
        ).splitlines()
        count_b = next(line for line in count_b if line.isdigit())
        assert count_a == "1", f"expected Org A to see 1 schema, got {count_a}"
        assert count_b == "1", f"expected Org B to see 1 schema, got {count_b}"
        print("PostgreSQL local acceptance: PASS")
        print(f"Applied migrations ({len(applied)}): " + ", ".join(applied))
        print("Verified: old imports preserved; two-tenant project/schema/import FKs; duplicate version rejected; schema and import link immutable; tenant RLS isolated.")
        print(f"Disposable database: {DB_NAME}")
        return 0
    finally:
        psql(f' DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)', database="postgres")


if __name__ == "__main__":
    sys.exit(main())
