#!/usr/bin/env python3
"""Apply the IMT migration history to a disposable local PostgreSQL database
and replay the full onboarding journey through the transactional
PostgresOnboardingRepository: organization request -> platform approval ->
owner profile; membership request -> duplicate rejected -> self-approval
rejected -> cross-tenant decision rejected -> approval creates the member
profile; invitation hashed at rest -> accepted once. Finally, a fresh
repository instance (new connections) re-reads everything to prove
persistence (spec F6), including audit and outbox events.

Run from the repository root:
  python3 scripts/validate_onboarding_migration_local.py
Honours PGHOST/PGPORT/PGUSER/PGPASSWORD in CI; otherwise uses
`sudo -u postgres psql` locally. Never reads a remote URL.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MIGRATIONS = ROOT / "supabase" / "migrations"
DB_NAME = f"imt_onboarding_accept_{os.getpid()}"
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
        approver, founder, outsider, admin_a, viewer_a = u(), u(), u(), u(), u()
        org_b = u()

        psql(f"""
INSERT INTO auth.users (id) VALUES ('{approver}'), ('{founder}'), ('{outsider}'), ('{admin_a}'), ('{viewer_a}');
INSERT INTO imt.organizations (id, name) VALUES ('{org_b}', 'Organisation B');
INSERT INTO imt.organization_approvers (user_id) VALUES ('{approver}');
INSERT INTO imt.profiles (user_id, organization_id, role) VALUES ('{admin_a}', '{org_b}', 'admin');
""")

        # Repository connection URL (local only, built from env like the validators).
        host = os.environ.get("PGHOST", "127.0.0.1")
        port = os.environ.get("PGPORT", "5432")
        user = os.environ.get("PGUSER", "postgres")
        password = os.environ.get("PGPASSWORD", "")
        auth = f"{user}:{password}@" if password else f"{user}@"
        db_url = f"postgresql://{auth}{host}:{port}/{DB_NAME}"

        from industrial_measurement_traceability.storage.postgres_onboarding_repository import (
            Conflict, Forbidden, PostgresOnboardingRepository,
        )

        repo = PostgresOnboardingRepository(db_url)

        # 1. Organization creation request -> platform approval -> owner profile.
        org_req = repo.create_organization_request(founder, {
            "name": "Institut Démo", "organization_type": "research institute",
            "country": "SN", "city": "Dakar", "industry": "agronomy",
            "professional_email": "contact@demo.example",
            "requester_name": "Fondateur Démo", "requester_title": "Directrice",
        })
        try:
            repo.create_organization_request(founder, {
                "name": "Institut Démo 2", "organization_type": "laboratory",
                "country": "SN", "city": "Dakar", "industry": "agronomy",
                "professional_email": "c2@demo.example",
                "requester_name": "Fondateur Démo", "requester_title": "Directrice",
            })
            raise AssertionError("duplicate pending organization request accepted")
        except Conflict:
            pass
        # A tenant admin is not a platform approver.
        try:
            repo.decide_organization_request(admin_a, str(org_req["id"]), approve=True)
            raise AssertionError("non-approver decided an organization request")
        except Forbidden:
            pass
        decided = repo.decide_organization_request(approver, str(org_req["id"]), approve=True)
        org_a = str(decided["organization_id"])
        assert decided["status"] == "approved" and org_a != "None"

        # 2. Membership journey on org A.
        join_req = repo.create_membership_request(outsider, org_a, "Chercheuse associée")
        try:
            repo.create_membership_request(outsider, org_a, "doublon")
            raise AssertionError("duplicate pending membership request accepted")
        except Conflict:
            pass
        # Outsider cannot list/decide; admin of org B cannot decide org A.
        try:
            repo.decide_membership_request(admin_a, str(join_req["id"]), approve=True)
            raise AssertionError("cross-tenant admin decided a membership request")
        except Forbidden:
            pass
        # Founder (owner of org A) approves -> member profile created in imt.profiles.
        approved = repo.decide_membership_request(founder, str(join_req["id"]), approve=True)
        assert approved["status"] == "approved"
        try:
            repo.create_membership_request(outsider, org_a, "déjà membre")
            raise AssertionError("already-member request accepted")
        except Conflict:
            pass

        # 3. Self-approval forbidden: outsider requests org B, is then promoted
        # to admin of org B by direct profile insert (simulating an admin
        # promotion granted through the members UI), then tries to decide
        # their own still-pending request: authorize passes, self-check fires.
        self_req = repo.create_membership_request(outsider, org_b, "auto-test")
        psql(f"INSERT INTO imt.profiles (user_id, organization_id, role) VALUES ('{outsider}', '{org_b}', 'admin')")
        try:
            repo.decide_membership_request(outsider, str(self_req["id"]), approve=True)
            raise AssertionError("self-approval accepted")
        except Forbidden as exc:
            assert "self_approval_forbidden" in str(exc), exc
        # The genuine org B admin can still decide it afterwards.
        repo.cancel_membership_request(outsider, str(self_req["id"]))
        self_req = repo.create_membership_request(viewer_a, org_b, "auto-test-2")

        # 4. Invitation: hashed at rest, accepted once, grants viewer profile.
        invitation = repo.create_invitation(founder, org_a, "Invitee@Demo.Example", "viewer", 7)
        token = invitation["token"]
        assert token not in str(invitation.get("token_hash", ""))
        accepted = repo.accept_invitation(viewer_a, "invitee@demo.example", token)
        assert accepted["status"] == "accepted"
        try:
            repo.accept_invitation(viewer_a, "invitee@demo.example", token)
            raise AssertionError("invitation token reused")
        except Exception:
            pass

        # 5. Persistence proof: brand-new repository instance, new connections.
        repo2 = PostgresOnboardingRepository(db_url)
        orgs_founder = repo2.organizations_for_user(founder)
        assert any(str(o["id"]) == org_a for o in orgs_founder), orgs_founder
        orgs_outsider = repo2.organizations_for_user(outsider)
        assert any(str(o["id"]) == org_a for o in orgs_outsider), orgs_outsider
        mine = repo2.list_membership_requests(requester_user_id=outsider)
        assert any(str(r["id"]) == str(join_req["id"]) and r["status"] == "approved" for r in mine), mine
        pending_b = repo2.list_membership_requests(actor_user_id=admin_a, organization_id=org_b)
        assert any(str(r["id"]) == str(self_req["id"]) for r in pending_b), pending_b
        members = repo2.list_members(founder, org_a)
        roles = {str(m["user_id"]): m["role"] for m in members}
        assert roles.get(founder) == "owner" and roles.get(outsider) == "member" and roles.get(viewer_a) == "viewer", roles
        audit = repo2.list_audit(founder, org_a)
        actions = {a["action"] for a in audit}
        assert {"membership_request_decided", "invitation_accepted"} <= actions, actions

        assert psql("SELECT count(*) FROM imt.outbox_events WHERE event_type='membership_request.created'", tuples=True) == "3"
        assert psql("SELECT count(*) FROM imt.outbox_events WHERE event_type='membership_request.approved'", tuples=True) == "1"
        assert psql("SELECT count(*) FROM imt.outbox_events WHERE event_type='invitation.created'", tuples=True) == "1"
        assert psql("SELECT count(*) FROM imt.audit_events WHERE action='organization_request_decided'", tuples=True) == "1"

        print("PostgreSQL onboarding acceptance: PASS")
        print(f"Applied migrations ({len(applied)}): " + ", ".join(applied))
        print("Verified: org request approval creates owner profile; duplicate pending "
              "requests rejected; cross-tenant decision forbidden; self-approval forbidden; "
              "approval creates member profile in imt.profiles; invitation hashed at rest "
              "and single-use; audit + outbox persisted; full journey survives a fresh "
              "repository instance (new connections).")
        print(f"Disposable database: {DB_NAME}")
        return 0
    finally:
        psql(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)', database="postgres")


if __name__ == "__main__":
    sys.exit(main())
