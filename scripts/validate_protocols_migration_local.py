#!/usr/bin/env python3
"""Apply the IMT migration history (incl. protocols/experiments) to a
disposable local PostgreSQL database and assert the critical constraints.

Run from the repository root: python scripts/validate_protocols_migration_local.py
Honours PGHOST/PGPORT/PGUSER/PGPASSWORD in CI; otherwise uses
`sudo -u postgres psql` locally. Never reads a remote URL, drops only the
uniquely named database it creates.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "supabase" / "migrations"
DB_NAME = f"imt_protocols_accept_{os.getpid()}"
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

        u = lambda: str(uuid.uuid4())  # noqa: E731
        org_a, org_b = u(), u()
        user_a, user_b = u(), u()
        proj_a, proj_b = u(), u()
        prot_a, prot_b = u(), u()
        schema_a = u()
        exp_a, exp_noschema = u(), u()
        imp_legacy, imp_ok, imp_noschema = u(), u(), u()
        digest_a, digest_p = "a" * 64, "1" * 64

        psql(f"""
INSERT INTO auth.users (id) VALUES ('{user_a}'), ('{user_b}');
INSERT INTO imt.organizations (id, name) VALUES ('{org_a}', 'Org A'), ('{org_b}', 'Org B');
INSERT INTO imt.profiles (user_id, organization_id, role) VALUES
 ('{user_a}', '{org_a}', 'owner'), ('{user_b}', '{org_b}', 'owner');
INSERT INTO imt.monitoring_projects (id, organization_id, name, status) VALUES
 ('{proj_a}', '{org_a}', 'Projet A', 'active'),
 ('{proj_b}', '{org_b}', 'Projet B', 'active');
INSERT INTO imt.scientific_dataset_schemas
 (id, organization_id, project_id, schema_id, version, discipline_id, title,
  contract_version, schema_sha256, schema_json, created_by)
VALUES ('{schema_a}', '{org_a}', '{proj_a}', 'mil.crop-trial', '1.0.0', 'agronomy',
  'Mil A', 'imt-scientific-dataset.v1', '{digest_a}', '{{"version":"1.0.0"}}'::jsonb, '{user_a}');
INSERT INTO imt.protocols
 (id, organization_id, project_id, code, version, title, contract_version,
  protocol_sha256, protocol_json, status, created_by)
VALUES
 ('{prot_a}', '{org_a}', '{proj_a}', 'mil.protocol', '1.0.0', 'Protocole A',
  'imt-protocol.v1', '{digest_p}', '{{"version":"1.0.0"}}'::jsonb, 'active', '{user_a}'),
 ('{prot_b}', '{org_b}', '{proj_b}', 'mil.protocol', '1.0.0', 'Protocole B',
  'imt-protocol.v1', '{'2' * 64}', '{{"version":"1.0.0"}}'::jsonb, 'active', '{user_b}');
INSERT INTO imt.experiments
 (id, organization_id, project_id, protocol_id, protocol_version,
  scientific_schema_id, scientific_schema_version, scientific_schema_sha256,
  code, title, status, created_by)
VALUES
 ('{exp_a}', '{org_a}', '{proj_a}', '{prot_a}', '1.0.0',
  '{schema_a}', '1.0.0', '{digest_a}', 'EXP-A1', 'Essai A1', 'running', '{user_a}'),
 ('{exp_noschema}', '{org_a}', '{proj_a}', '{prot_a}', '1.0.0',
  NULL, NULL, NULL, 'EXP-A2', 'Essai A2 sans schéma', 'planned', '{user_a}');
INSERT INTO imt.imports (id, organization_id, created_by, trace_id, contract_version)
 VALUES ('{imp_legacy}', '{org_a}', '{user_a}', 'csv:legacy-{os.getpid()}', 'imt-csv-import.v1');
INSERT INTO imt.imports
 (id, organization_id, created_by, trace_id, contract_version,
  scientific_project_id, scientific_schema_id, scientific_schema_version, scientific_schema_sha256,
  experiment_id, protocol_id)
VALUES ('{imp_ok}', '{org_a}', '{user_a}', 'csv:linked-{os.getpid()}', 'imt-csv-import.v1',
 '{proj_a}', '{schema_a}', '1.0.0', '{digest_a}', '{exp_a}', '{prot_a}');
INSERT INTO imt.imports
 (id, organization_id, created_by, trace_id, contract_version,
  scientific_project_id, scientific_schema_id, scientific_schema_version, scientific_schema_sha256,
  experiment_id, protocol_id)
VALUES ('{imp_noschema}', '{org_a}', '{user_a}', 'csv:noschema-{os.getpid()}', 'imt-csv-import.v1',
 '{proj_a}', '{schema_a}', '1.0.0', '{digest_a}', '{exp_noschema}', '{prot_a}');
""")

        assert psql(f"SELECT count(*) FROM imt.imports WHERE id='{imp_legacy}' AND experiment_id IS NULL", tuples=True) == "1"
        assert psql(f"SELECT count(*) FROM imt.imports WHERE id='{imp_ok}' AND experiment_id='{exp_a}'", tuples=True) == "1"

        def imp(org, user, trace, proj, schema, sver, sdigest, exp, prot):
            vals = []
            for v in (proj, schema, sver, sdigest, exp, prot):
                vals.append("NULL" if v is None else f"'{v}'")
            return (
                "INSERT INTO imt.imports (organization_id, created_by, trace_id, contract_version,"
                " scientific_project_id, scientific_schema_id, scientific_schema_version,"
                " scientific_schema_sha256, experiment_id, protocol_id) VALUES "
                f"('{org}', '{user}', '{trace}', 'imt-csv-import.v1', "
                + ", ".join(vals) + ")"
            )

        pid = os.getpid()
        # Foreign protocol (other tenant) -> 23503
        expect_sqlstate(imp(org_a, user_a, f"csv:fp-{pid}", proj_a, schema_a, "1.0.0", digest_a, exp_a, prot_b), "23503")
        # Experiment from another project (proj_b does not own exp_a) -> 23503
        expect_sqlstate(imp(org_a, user_a, f"csv:fx-{pid}", proj_b, schema_a, "1.0.0", digest_a, exp_a, prot_a), "23503")
        # Experiment without protocol (partial link) -> 23514 CHECK
        expect_sqlstate(imp(org_a, user_a, f"csv:partial-{pid}", proj_a, schema_a, "1.0.0", digest_a, exp_a, None), "23514")
        # Protocol without experiment (partial link) -> 23514 CHECK
        expect_sqlstate(imp(org_a, user_a, f"csv:partial2-{pid}", proj_a, schema_a, "1.0.0", digest_a, None, prot_a), "23514")
        # Experiment present but scientific link left NULL (MATCH SIMPLE bypass
        # attempt) -> rejected by the consistency trigger (BEFORE triggers run
        # before CHECKs, so 23503 is raised first; the CHECK is defence in depth)
        expect_sqlstate(imp(org_a, user_a, f"csv:bypass-{pid}", None, None, None, None, exp_a, prot_a), "23503")
        # Wrong schema version for the experiment -> 23503 (FK to experiment ref key)
        expect_sqlstate(imp(org_a, user_a, f"csv:wschema-{pid}", proj_a, schema_a, "9.9.9", digest_a, exp_a, prot_a), "23503")
        # Experiment bound to wrong protocol version -> 23503 on experiments insert
        expect_sqlstate(
            f"INSERT INTO imt.experiments (organization_id, project_id, protocol_id, protocol_version, code, title, created_by)"
            f" VALUES ('{org_a}', '{proj_a}', '{prot_a}', '9.9.9', 'EXP-BAD', 'Bad', '{user_a}')", "23503")
        # Experiment in wrong project for its protocol -> 23503
        expect_sqlstate(
            f"INSERT INTO imt.experiments (organization_id, project_id, protocol_id, protocol_version, code, title, created_by)"
            f" VALUES ('{org_a}', '{proj_b}', '{prot_a}', '1.0.0', 'EXP-BAD2', 'Bad2', '{user_a}')", "23503")
        # Experiment with schema of another project -> 23503
        expect_sqlstate(
            f"INSERT INTO imt.experiments (organization_id, project_id, protocol_id, protocol_version, scientific_schema_id, scientific_schema_version, scientific_schema_sha256, code, title, created_by)"
            f" VALUES ('{org_a}', '{proj_a}', '{prot_a}', '1.0.0', '{schema_a}', '1.0.0', '{digest_a}', 'EXP-BAD3', 'Bad3', '{user_a}')"
            .replace(f"'{proj_a}', '{prot_a}'", f"'{proj_b}', '{prot_a}'"), "23503")
        # Partial scientific link on experiment (schema id without version) -> 23514
        expect_sqlstate(
            f"INSERT INTO imt.experiments (organization_id, project_id, protocol_id, protocol_version, scientific_schema_id, code, title, created_by)"
            f" VALUES ('{org_a}', '{proj_a}', '{prot_a}', '1.0.0', '{schema_a}', 'EXP-BAD4', 'Bad4', '{user_a}')", "23514")
        # Duplicate protocol version -> 23505
        expect_sqlstate(
            f"INSERT INTO imt.protocols (organization_id, project_id, code, version, title, contract_version, protocol_sha256, protocol_json, created_by)"
            f" VALUES ('{org_a}', '{proj_a}', 'mil.protocol', '1.0.0', 'Dup', 'imt-protocol.v1', '{'3' * 64}', '{{}}'::jsonb, '{user_a}')", "23505")
        # Protocol immutability -> 55000
        expect_sqlstate(f"UPDATE imt.protocols SET title='tampered' WHERE id='{prot_a}'", "55000")
        expect_sqlstate(f"DELETE FROM imt.protocols WHERE id='{prot_a}'", "55000")
        # Experiment binding immutability -> 55000
        expect_sqlstate(f"UPDATE imt.experiments SET protocol_version='2.0.0' WHERE id='{exp_a}'", "55000")
        # Import provenance immutability -> 55000
        expect_sqlstate(f"UPDATE imt.imports SET experiment_id='{exp_noschema}' WHERE id='{imp_ok}'", "55000")

        # RLS: each authenticated user sees only their tenant's protocols/experiments.
        for table, expected in (("imt.protocols", "1"), ("imt.experiments", "2")):
            count_a = psql(
                f"BEGIN; SET LOCAL ROLE authenticated; SET LOCAL request.jwt.claim.sub='{user_a}'; SELECT count(*) FROM {table}; COMMIT;",
                tuples=True).splitlines()
            count_a = next(line for line in count_a if line.isdigit())
            count_b = psql(
                f"BEGIN; SET LOCAL ROLE authenticated; SET LOCAL request.jwt.claim.sub='{user_b}'; SELECT count(*) FROM {table}; COMMIT;",
                tuples=True).splitlines()
            count_b = next(line for line in count_b if line.isdigit())
            exp_b = "1" if table == "imt.protocols" else "0"
            assert count_a == expected, f"{table} org A: expected {expected}, got {count_a}"
            assert count_b == exp_b, f"{table} org B: expected {exp_b}, got {count_b}"

        print("PostgreSQL protocols/experiments acceptance: PASS")
        print(f"Applied migrations ({len(applied)}): " + ", ".join(applied))
        print("Verified: historical imports preserved; protocol/schema/project composite FKs; "
              "partial-link CHECKs close the MATCH SIMPLE NULL bypass; protocol immutable; "
              "experiment and import bindings immutable; tenant RLS isolated.")
        print(f"Disposable database: {DB_NAME}")
        return 0
    finally:
        psql(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)', database="postgres")


if __name__ == "__main__":
    sys.exit(main())
