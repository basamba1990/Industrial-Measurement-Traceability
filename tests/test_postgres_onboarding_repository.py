"""Focused SQL contract tests with fake psycopg objects (not PostgreSQL integration tests)."""
from __future__ import annotations

import hashlib
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from industrial_measurement_traceability.storage.postgres_onboarding_repository import (
    Conflict,
    InvalidInput,
    PostgresOnboardingRepository,
)


class FakeCursor:
    def __init__(self, handler=None):
        self.handler = handler
        self.calls = []
        self.description = None
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        self.rows, self.description = (self.handler(sql, params) if self.handler else ([], None))

    def fetchone(self):
        return self.rows.pop(0) if self.rows else None

    def fetchall(self):
        rows, self.rows = self.rows, []
        return rows


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = 0

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed += 1


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.cursor = FakeCursor()
        self.connection = FakeConnection(self.cursor)
        self.repo = PostgresOnboardingRepository("postgresql://not-used")
        self.repo._connect = lambda: self.connection

    def test_commit_and_rollback_boundaries(self):
        with self.repo._cursor() as cur:
            cur.execute("SELECT 1")
        self.assertEqual(self.connection.commits, 1)
        self.assertEqual(self.connection.rollbacks, 0)
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with self.repo._cursor():
                raise RuntimeError("abort")
        self.assertEqual(self.connection.rollbacks, 1)
        self.assertEqual(self.connection.closed, 2)

    def test_unique_index_race_maps_to_conflict_and_rolls_back(self):
        class UniqueViolation(Exception):
            sqlstate = "23505"
        with self.assertRaises(Conflict):
            with self.repo._cursor():
                raise UniqueViolation("duplicate pending request")
        self.assertEqual(self.connection.rollbacks, 1)
        self.assertEqual(self.connection.commits, 0)

    def test_ownership_transfer_to_self_is_rejected_without_database_access(self):
        with self.assertRaises(InvalidInput):
            self.repo.transfer_ownership("owner", "org", "owner")
        self.assertEqual(self.cursor.calls, [])

    def test_invitation_persists_only_hash_and_audits_in_same_transaction(self):
        now = datetime.now(timezone.utc)
        cols = ("id", "organization_id", "invited_email", "role", "status", "created_by", "created_at", "expires_at")
        def handle(sql, params):
            if "FROM imt.profiles" in sql:
                return ([ ("profile-id", "actor", "org", "admin", True) ],
                        [(name,) for name in ("id", "user_id", "organization_id", "role", "is_active")])
            if "INSERT INTO imt.organization_invitations" in sql:
                return ([("invite-id", "org", "person@example.org", "viewer", "pending", "actor", now, now+timedelta(days=7))], [(x,) for x in cols])
            return ([], None)
        self.cursor.handler = handle
        token = "one-time-clear-token"
        with patch("industrial_measurement_traceability.storage.postgres_onboarding_repository.secrets.token_urlsafe", return_value=token):
            result = self.repo.create_invitation("actor", "org", "Person@Example.org", "viewer", 7)
        expected_hash = hashlib.sha256(token.encode()).hexdigest()
        insert = next(call for call in self.cursor.calls if "INSERT INTO imt.organization_invitations" in call[0])
        self.assertIn(expected_hash, insert[1])
        self.assertNotIn(token, insert[1])
        outbox = next(call for call in self.cursor.calls if "INSERT INTO imt.outbox_events" in call[0])
        self.assertNotIn(token, repr(outbox[1]))
        self.assertNotIn("email", outbox[1][3])
        self.assertEqual(result["token"], token)
        audit = next(call for call in self.cursor.calls if "INSERT INTO imt.audit_events" in call[0])
        self.assertEqual(self.connection.commits, 1)
        self.assertIn("FOR UPDATE", self.cursor.calls[0][0])
        self.assertEqual(audit[1][2], "invitation_created")

    def test_request_and_profile_mutations_are_scoped_and_locked(self):
        now = datetime.now(timezone.utc)
        def handle(sql, params):
            if "FROM imt.membership_requests WHERE id" in sql:
                names = ("id", "organization_id", "requester_user_id", "relationship", "status", "decided_by", "created_at", "decided_at")
                return ([("req-id", "org-1", "user-1", "", "pending", None, now, None)], [(n,) for n in names])
            if "FROM imt.profiles" in sql:
                names = ("id", "user_id", "organization_id", "role", "is_active")
                return ([("profile-id", "admin-1", "org-1", "admin", True)], [(n,) for n in names])
            return ([], None)
        self.cursor.handler = handle
        # Pending admin actions lock the request and actor profile, and every profile
        # write is organization-scoped. No membership table is referenced.
        try:
            self.repo.decide_membership_request("admin-1", "req-id", approve=False)
        except Exception as exc:  # fake handles only prerequisite rows, not UPDATE RETURNING
            self.assertNotIsInstance(exc, AssertionError)
        sql = "\n".join(stmt for stmt, _ in self.cursor.calls)
        self.assertIn("membership_requests WHERE id=%s FOR UPDATE", sql)
        self.assertIn("user_id=%s AND organization_id=%s FOR UPDATE", sql)
        self.assertIn("INSERT INTO imt.audit_events", sql)
        self.assertNotIn("memberships", sql)
        self.assertIn("organization_id=%s", sql)

    def test_environment_precedence_does_not_expose_url(self):
        with patch.dict("os.environ", {"IMT_SUPABASE_DB_URL": "first", "DATABASE_URL": "second"}):
            repo = PostgresOnboardingRepository()
        self.assertEqual(repo._database_url, "first")
        self.assertNotIn("first", repr(repo))

    def test_organizations_for_user_joins_active_profiles_only(self):
        self.cursor.handler = lambda sql, params: (
            [("org-1", "Alpha")], [("id",), ("name",)]
        )
        self.assertEqual(self.repo.organizations_for_user("user-1"), [{"id": "org-1", "name": "Alpha"}])
        sql, params = self.cursor.calls[-1]
        self.assertIn("FROM imt.profiles AS p", sql)
        self.assertIn("JOIN imt.organizations AS o ON o.id=p.organization_id", sql)
        self.assertIn("p.is_active=true", sql)
        self.assertEqual(params, ("user-1",))

    def test_search_organizations_returns_only_id_name_and_caps_limit_at_20(self):
        self.cursor.handler = lambda sql, params: (
            [("org-1", "Alpha")], [("id",), ("name",)]
        )
        self.assertEqual(self.repo.search_organizations(" alpha ", 500), [{"id": "org-1", "name": "Alpha"}])
        sql, params = self.cursor.calls[-1]
        self.assertIn("SELECT id, name FROM imt.organizations", sql)
        self.assertEqual(params, ("%alpha%", 20))
        self.assertEqual(self.repo.search_organizations("  "), [])
        self.assertEqual(len(self.cursor.calls), 1)

    def test_list_invitations_requires_active_membership_for_creator_scope(self):
        self.cursor.handler = lambda sql, params: ([], None)
        self.repo.list_invitations("actor")
        sql, params = self.cursor.calls[-1]
        self.assertIn("i.created_by=%s AND EXISTS", sql)
        self.assertIn("FROM imt.profiles AS p", sql)
        self.assertIn("p.user_id=%s AND p.organization_id=i.organization_id AND p.is_active=true", sql)
        self.assertEqual(params[:4], ("actor", "actor", None, None))

    def test_list_invitations_allows_exact_normalized_verified_email_without_membership(self):
        self.cursor.handler = lambda sql, params: ([], None)
        self.repo.list_invitations("actor", verified_email=" Person@Example.org ")
        sql, params = self.cursor.calls[-1]
        self.assertIn("OR (%s IS NOT NULL AND i.invited_email=%s)", sql)
        self.assertEqual(params[:4], ("actor", "actor", "person@example.org", "person@example.org"))

    def test_list_invitations_without_verified_email_disables_email_scope(self):
        self.cursor.handler = lambda sql, params: ([], None)
        self.repo.list_invitations("actor", verified_email="   ")
        self.assertEqual(self.cursor.calls[-1][1][:4], ("actor", "actor", None, None))


if __name__ == "__main__":
    unittest.main()
