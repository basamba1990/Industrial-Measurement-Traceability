"""Transactional PostgreSQL repository for IMT organization onboarding/admin flows.

All principals (user IDs and verified email addresses) must be resolved by the
trusted API/authentication layer, never copied from untrusted request fields.
This repository is deliberately not wired into the current API. It uses only
existing ``imt`` tables; ``imt.profiles`` is the membership authority.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator


class OnboardingRepositoryError(Exception):
    """Base class for predictable onboarding repository failures."""


class NotFound(OnboardingRepositoryError):
    """Requested row is absent or not visible to the operation."""


class Conflict(OnboardingRepositoryError):
    """A pending/state constraint or existing membership prevents the action."""


class Forbidden(OnboardingRepositoryError):
    """Actor lacks the required organization/platform authority."""


class InvalidInput(OnboardingRepositoryError):
    """Input violates the repository's workflow contract."""


class InvitationUnavailable(NotFound):
    """Invitation token is invalid, expired, revoked, or already consumed."""


def _dict_rows(cur: Any) -> list[dict[str, Any]]:
    names = [col.name if hasattr(col, "name") else col[0] for col in (cur.description or [])]
    return [dict(zip(names, row)) for row in cur.fetchall()]


class PostgresOnboardingRepository:
    """Server-side transaction repository for onboarding and organization admin."""

    def __init__(self, database_url: str | None = None) -> None:
        self._database_url = (database_url or os.getenv("IMT_SUPABASE_DB_URL")
                              or os.getenv("DATABASE_URL") or "")
        if not self._database_url:
            raise ValueError("Database URL required via IMT_SUPABASE_DB_URL or DATABASE_URL")

    def organizations_for_user(self, user_id: str) -> list[dict[str, Any]]:
        """Return organizations for active memberships only."""
        with self._cursor() as cur:
            cur.execute("SELECT o.id, o.name FROM imt.profiles AS p "
                        "JOIN imt.organizations AS o ON o.id=p.organization_id "
                        "WHERE p.user_id=%s AND p.is_active=true ORDER BY o.name, o.id", (user_id,))
            return _dict_rows(cur)

    def search_organizations(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search organization names and return only id/name (hard cap: 20)."""
        if not isinstance(query, str) or not query.strip():
            return []
        bounded_limit = max(0, min(int(limit), 20))
        if bounded_limit == 0:
            return []
        with self._cursor() as cur:
            cur.execute("SELECT id, name FROM imt.organizations WHERE name ILIKE %s "
                        "ORDER BY name, id LIMIT %s", (f"%{query.strip()}%", bounded_limit))
            return _dict_rows(cur)

    def _connect(self) -> Any:
        try:
            import psycopg  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError('psycopg is not installed; install "psycopg[binary]"') from exc
        return psycopg.connect(self._database_url, prepare_threshold=None)

    @contextmanager
    def _cursor(self) -> Iterator[Any]:
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception as exc:
            conn.rollback()
            # Partial unique indexes are the final arbiter for concurrent
            # duplicate pending requests; expose those races as a safe 409.
            if getattr(exc, "sqlstate", None) == "23505":
                raise Conflict("conflicting_state") from exc
            raise
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _one(cur: Any) -> dict[str, Any] | None:
        rows = _dict_rows(cur)
        return rows[0] if rows else None

    @staticmethod
    def _audit(cur: Any, actor: str | None, org: str | None, action: str,
               kind: str, target: str | None, metadata: dict[str, Any] | None = None) -> None:
        cur.execute("INSERT INTO imt.audit_events (organization_id, actor_user_id, action, target_type, target_id, metadata) "
                    "VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
                    (org, actor, action, kind, target, json.dumps(metadata or {})))

    @staticmethod
    def _profile(cur: Any, user_id: str, org_id: str, *, lock: bool = False) -> dict[str, Any] | None:
        cur.execute("SELECT id, user_id, organization_id, role, is_active FROM imt.profiles "
                    "WHERE user_id=%s AND organization_id=%s" + (" FOR UPDATE" if lock else ""),
                    (user_id, org_id))
        return PostgresOnboardingRepository._one(cur)

    @classmethod
    def _authorize(cls, cur: Any, actor: str, org: str, *, admin: bool = False,
                   owner: bool = False) -> dict[str, Any]:
        p = cls._profile(cur, actor, org, lock=True)
        if not p or not p["is_active"]:
            raise Forbidden("organization_access_denied")
        if owner and p["role"] != "owner":
            raise Forbidden("owner_required")
        if admin and p["role"] not in {"owner", "admin"}:
            raise Forbidden("admin_required")
        return p

    @staticmethod
    def _locked_request(cur: Any, table: str, request_id: str) -> dict[str, Any] | None:
        if table not in {"organization_requests", "membership_requests"}:
            raise ValueError("invalid internal table")
        cur.execute(f"SELECT * FROM imt.{table} WHERE id=%s FOR UPDATE", (request_id,))
        return PostgresOnboardingRepository._one(cur)

    @staticmethod
    def _platform_approver(cur: Any, actor: str) -> None:
        cur.execute("SELECT user_id FROM imt.organization_approvers WHERE user_id=%s FOR UPDATE", (actor,))
        if not cur.fetchone():
            raise Forbidden("platform_approval_required")

    def create_organization_request(self, requester_user_id: str, values: dict[str, Any]) -> dict[str, Any]:
        required = ("name", "organization_type", "country", "city", "industry", "professional_email", "requester_name", "requester_title")
        if any(not isinstance(values.get(k), str) or not values[k].strip() for k in required):
            raise InvalidInput("invalid_request")
        cols = required + ("short_name", "address", "website", "reason")
        data = {k: values.get(k) for k in cols}
        data["name"] = data["name"].strip()[:200]
        for key, value in data.items():
            if isinstance(value, str):
                data[key] = value.strip()
        with self._cursor() as cur:
            cur.execute("SELECT id FROM imt.organization_requests WHERE requester_user_id=%s AND status='pending' FOR UPDATE", (requester_user_id,))
            if cur.fetchone():
                raise Conflict("pending_request_exists")
            cols_sql = ", ".join(("requester_user_id", *cols))
            cur.execute(f"INSERT INTO imt.organization_requests ({cols_sql}) VALUES ({', '.join(['%s'] * (len(cols)+1))}) RETURNING *",
                        (requester_user_id, *(data[c] for c in cols)))
            return self._one(cur) or {}

    def list_organization_requests(self, *, requester_user_id: str | None = None,
                                   approver_user_id: str | None = None,
                                   pending_only: bool = False, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = max(1, min(int(limit), 200)), max(0, int(offset))
        with self._cursor() as cur:
            if requester_user_id is not None:
                cur.execute("SELECT * FROM imt.organization_requests WHERE requester_user_id=%s ORDER BY created_at DESC LIMIT %s OFFSET %s", (requester_user_id, limit, offset))
            elif pending_only:
                if approver_user_id is None:
                    raise Forbidden("platform_approval_required")
                self._platform_approver(cur, approver_user_id)
                cur.execute("SELECT * FROM imt.organization_requests WHERE status='pending' ORDER BY created_at LIMIT %s OFFSET %s", (limit, offset))
            else:
                raise InvalidInput("requester or pending_only scope required")
            return _dict_rows(cur)

    def cancel_organization_request(self, actor_user_id: str, request_id: str) -> dict[str, Any]:
        with self._cursor() as cur:
            row = self._locked_request(cur, "organization_requests", request_id)
            if not row or row["requester_user_id"] != actor_user_id or row["status"] != "pending":
                raise NotFound("request_not_found")
            cur.execute("UPDATE imt.organization_requests SET status='cancelled' WHERE id=%s RETURNING *", (request_id,))
            updated = self._one(cur) or {}
            self._audit(cur, actor_user_id, None, "organization_request_cancelled", "organization_request", request_id)
            return updated

    def decide_organization_request(self, actor_user_id: str, request_id: str, *, approve: bool,
                                   reason: str | None = None) -> dict[str, Any]:
        with self._cursor() as cur:
            self._platform_approver(cur, actor_user_id)
            row = self._locked_request(cur, "organization_requests", request_id)
            if not row or row["status"] != "pending":
                raise NotFound("request_not_pending")
            org_id = None
            if approve:
                cur.execute("INSERT INTO imt.organizations (name, short_name, organization_type, country, city, address, industry, website, professional_email) "
                            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                            tuple(row.get(k) for k in ("name", "short_name", "organization_type", "country", "city", "address", "industry", "website", "professional_email")))
                created = cur.fetchone()
                org_id = created[0]
                cur.execute("INSERT INTO imt.profiles (user_id, organization_id, role, is_active) VALUES (%s,%s,'owner',true)", (row["requester_user_id"], org_id))
            status = "approved" if approve else "rejected"
            cur.execute("UPDATE imt.organization_requests SET status=%s, organization_id=%s, decided_by=%s, decision_reason=%s, decided_at=now() WHERE id=%s RETURNING *",
                        (status, org_id, actor_user_id, (reason or "")[:300], request_id))
            result = self._one(cur) or {}
            self._audit(cur, actor_user_id, org_id, "organization_request_decided", "organization_request", request_id, {"decision": status})
            return result

    def create_membership_request(self, requester_user_id: str, organization_id: str, relationship: str = "") -> dict[str, Any]:
        if not isinstance(relationship, str) or len(relationship) > 200:
            raise InvalidInput("invalid_relationship")
        with self._cursor() as cur:
            cur.execute("SELECT id FROM imt.organizations WHERE id=%s FOR UPDATE", (organization_id,))
            if not cur.fetchone():
                raise NotFound("organization_not_found")
            profile = self._profile(cur, requester_user_id, organization_id, lock=True)
            if profile and profile["is_active"]:
                raise Conflict("already_member")
            cur.execute("SELECT id FROM imt.membership_requests WHERE organization_id=%s AND requester_user_id=%s AND status='pending' FOR UPDATE", (organization_id, requester_user_id))
            if cur.fetchone():
                raise Conflict("pending_request_exists")
            cur.execute("INSERT INTO imt.membership_requests (organization_id, requester_user_id, relationship) VALUES (%s,%s,%s) RETURNING *", (organization_id, requester_user_id, relationship))
            created = self._one(cur) or {}
            # Notification queued in-app only; no email is claimed sent.
            cur.execute("INSERT INTO imt.outbox_events (event_type, organization_id, aggregate_id, payload) VALUES (%s,%s,%s,%s::jsonb)",
                        ("membership_request.created", organization_id, created.get("id"), json.dumps({"membership_request_id": str(created.get("id"))})))
            self._audit(cur, requester_user_id, organization_id, "membership_request_created", "membership_request", str(created.get("id")))
            return created

    def list_membership_requests(self, *, requester_user_id: str | None = None,
                                 actor_user_id: str | None = None,
                                 organization_id: str | None = None, limit: int = 100,
                                 offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = max(1, min(int(limit), 200)), max(0, int(offset))
        with self._cursor() as cur:
            if requester_user_id:
                cur.execute("SELECT * FROM imt.membership_requests WHERE requester_user_id=%s ORDER BY created_at DESC LIMIT %s OFFSET %s", (requester_user_id, limit, offset))
            elif organization_id:
                if actor_user_id is None:
                    raise Forbidden("admin_required")
                self._authorize(cur, actor_user_id, organization_id, admin=True)
                cur.execute("SELECT * FROM imt.membership_requests WHERE organization_id=%s AND status='pending' ORDER BY created_at LIMIT %s OFFSET %s", (organization_id, limit, offset))
            else:
                raise InvalidInput("requester or organization scope required")
            return _dict_rows(cur)

    def cancel_membership_request(self, actor_user_id: str, request_id: str) -> dict[str, Any]:
        with self._cursor() as cur:
            row = self._locked_request(cur, "membership_requests", request_id)
            if not row or str(row["requester_user_id"]) != str(actor_user_id) or row["status"] != "pending":
                raise NotFound("request_not_found")
            cur.execute("UPDATE imt.membership_requests SET status='cancelled' WHERE id=%s RETURNING *", (request_id,))
            result = self._one(cur) or {}
            self._audit(cur, actor_user_id, row["organization_id"], "membership_request_cancelled", "membership_request", request_id)
            return result

    def decide_membership_request(self, actor_user_id: str, request_id: str, *, approve: bool) -> dict[str, Any]:
        with self._cursor() as cur:
            row = self._locked_request(cur, "membership_requests", request_id)
            if not row:
                raise NotFound("request_not_found")
            self._authorize(cur, actor_user_id, row["organization_id"], admin=True)
            if str(row["requester_user_id"]) == str(actor_user_id):
                raise Forbidden("self_approval_forbidden")
            if row["status"] != "pending":
                raise Conflict("request_not_pending")
            if approve:
                cur.execute("INSERT INTO imt.profiles (user_id, organization_id, role, is_active) VALUES (%s,%s,'member',true) "
                            "ON CONFLICT (organization_id,user_id) DO UPDATE SET role='member', is_active=true",
                            (row["requester_user_id"], row["organization_id"]))
            status = "approved" if approve else "rejected"
            cur.execute("UPDATE imt.membership_requests SET status=%s, decided_by=%s, decided_at=now() WHERE id=%s RETURNING *", (status, actor_user_id, request_id))
            result = self._one(cur) or {}
            cur.execute("INSERT INTO imt.outbox_events (event_type, organization_id, aggregate_id, payload) VALUES (%s,%s,%s,%s::jsonb)",
                        (f"membership_request.{status}", row["organization_id"], request_id, json.dumps({"membership_request_id": request_id, "decision": status})))
            self._audit(cur, actor_user_id, row["organization_id"], "membership_request_decided", "membership_request", request_id, {"decision": status})
            return result

    def create_invitation(self, actor_user_id: str, organization_id: str, email: str,
                          role: str = "member", expires_in_days: int = 7) -> dict[str, Any]:
        if role not in {"member", "viewer"}:
            raise InvalidInput("invalid_role")
        if not isinstance(email, str) or "@" not in email or type(expires_in_days) is not int or not 1 <= expires_in_days <= 30:
            raise InvalidInput("invalid_invitation")
        # Match the migration's lower(btrim(...)) constraint.
        email = email.strip().lower()
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._cursor() as cur:
            self._authorize(cur, actor_user_id, organization_id, admin=True)
            cur.execute("INSERT INTO imt.organization_invitations (organization_id, invited_email, role, token_hash, created_by, expires_at) "
                        "VALUES (%s,%s,%s,%s,%s,now()+(%s * interval '1 day')) RETURNING id, organization_id, invited_email, role, status, created_by, created_at, expires_at",
                        (organization_id, email, role, digest, actor_user_id, expires_in_days))
            invitation = self._one(cur) or {}
            # Deliberately no clear token or email-delivery claim in outbox payload.
            cur.execute("INSERT INTO imt.outbox_events (event_type, organization_id, aggregate_id, payload) VALUES (%s,%s,%s,%s::jsonb)",
                        ("invitation.created", organization_id, invitation["id"], json.dumps({"invitation_id": str(invitation["id"]), "role": role})))
            self._audit(cur, actor_user_id, organization_id, "invitation_created", "organization_invitation", str(invitation["id"]), {"role": role})
        return {**invitation, "token": token}

    def list_invitations(self, actor_user_id: str, *, verified_email: str | None = None,
                         limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = max(1, min(int(limit), 200)), max(0, int(offset))
        if verified_email is not None and not isinstance(verified_email, str):
            raise InvalidInput("invalid_verified_email")
        email = verified_email.strip().lower() if verified_email and verified_email.strip() else None
        with self._cursor() as cur:
            cur.execute("SELECT i.id, i.organization_id, i.invited_email, i.role, i.status, i.created_by, i.accepted_by, i.created_at, i.expires_at, i.accepted_at "
                        "FROM imt.organization_invitations AS i "
                        "WHERE (i.created_by=%s AND EXISTS (SELECT 1 FROM imt.profiles AS p "
                        "WHERE p.user_id=%s AND p.organization_id=i.organization_id AND p.is_active=true)) "
                        "OR (%s IS NOT NULL AND i.invited_email=%s) "
                        "ORDER BY i.created_at DESC LIMIT %s OFFSET %s",
                        (actor_user_id, actor_user_id, email, email, limit, offset))
            return _dict_rows(cur)

    def revoke_invitation(self, actor_user_id: str, invitation_id: str) -> dict[str, Any]:
        with self._cursor() as cur:
            cur.execute("SELECT id, organization_id, status FROM imt.organization_invitations WHERE id=%s FOR UPDATE", (invitation_id,))
            row = self._one(cur)
            if not row:
                raise NotFound("invitation_not_found")
            self._authorize(cur, actor_user_id, row["organization_id"], admin=True)
            if row["status"] != "pending":
                raise Conflict("invitation_not_pending")
            cur.execute("UPDATE imt.organization_invitations SET status='revoked' WHERE id=%s RETURNING id, organization_id, invited_email, role, status, created_by, created_at, expires_at", (invitation_id,))
            result = self._one(cur) or {}
            self._audit(cur, actor_user_id, row["organization_id"], "invitation_revoked", "organization_invitation", invitation_id)
            return result

    def accept_invitation(self, user_id: str, verified_email: str, token: str) -> dict[str, Any]:
        if not verified_email or not isinstance(token, str) or not token:
            raise Forbidden("verified_auth_email_required")
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._cursor() as cur:
            cur.execute("SELECT id, organization_id, invited_email, role, status, expires_at FROM imt.organization_invitations WHERE token_hash=%s FOR UPDATE", (digest,))
            inv = self._one(cur)
            if not inv or inv["status"] != "pending" or inv["expires_at"] <= datetime.now(timezone.utc):
                raise InvitationUnavailable("invitation_unavailable")
            if verified_email.strip().casefold() != inv["invited_email"]:
                raise Forbidden("invitation_email_mismatch")
            profile = self._profile(cur, user_id, inv["organization_id"], lock=True)
            if profile and profile["is_active"]:
                raise Conflict("already_member")
            cur.execute("INSERT INTO imt.profiles (user_id, organization_id, role, is_active) VALUES (%s,%s,%s,true) "
                        "ON CONFLICT (organization_id,user_id) DO UPDATE SET role=EXCLUDED.role, is_active=true",
                        (user_id, inv["organization_id"], inv["role"]))
            cur.execute("UPDATE imt.organization_invitations SET status='accepted', accepted_by=%s, accepted_at=now() WHERE id=%s AND status='pending' "
                        "RETURNING id, organization_id, invited_email, role, status, created_by, accepted_by, created_at, expires_at, accepted_at",
                        (user_id, inv["id"]))
            result = self._one(cur)
            if not result:
                raise InvitationUnavailable("invitation_unavailable")
            self._audit(cur, user_id, inv["organization_id"], "invitation_accepted", "organization_invitation", str(inv["id"]))
            return result

    def list_members(self, actor_user_id: str, organization_id: str) -> list[dict[str, Any]]:
        with self._cursor() as cur:
            self._authorize(cur, actor_user_id, organization_id)
            cur.execute("SELECT id, user_id, organization_id, role, is_active, created_at FROM imt.profiles WHERE organization_id=%s ORDER BY created_at", (organization_id,))
            return _dict_rows(cur)

    def update_member(self, actor_user_id: str, organization_id: str, target_user_id: str,
                      *, role: str | None = None, is_active: bool | None = None) -> dict[str, Any]:
        if role is not None and role not in {"admin", "member", "viewer"}:
            raise InvalidInput("invalid_role")
        with self._cursor() as cur:
            actor = self._authorize(cur, actor_user_id, organization_id, admin=True)
            target = self._profile(cur, target_user_id, organization_id, lock=True)
            if not target:
                raise NotFound("member_not_found")
            if target["role"] == "owner" or role == "owner":
                raise Forbidden("owner_change_requires_transfer")
            if actor["role"] == "admin" and (target["role"] == "admin" or role == "admin"):
                raise Forbidden("admin_cannot_manage_admin")
            next_role = role if role is not None else target["role"]
            next_active = bool(is_active) if is_active is not None else target["is_active"]
            cur.execute("UPDATE imt.profiles SET role=%s, is_active=%s WHERE organization_id=%s AND user_id=%s RETURNING id, user_id, organization_id, role, is_active, created_at",
                        (next_role, next_active, organization_id, target_user_id))
            result = self._one(cur) or {}
            self._audit(cur, actor_user_id, organization_id, "member_updated", "profile", target_user_id, {"role": next_role, "is_active": next_active})
            return result

    def transfer_ownership(self, actor_user_id: str, organization_id: str, target_user_id: str) -> dict[str, str]:
        if target_user_id == actor_user_id:
            raise InvalidInput("target_must_be_another_member")
        with self._cursor() as cur:
            self._authorize(cur, actor_user_id, organization_id, owner=True)
            cur.execute("SELECT id, user_id, role, is_active FROM imt.profiles WHERE organization_id=%s AND user_id IN (%s,%s) ORDER BY user_id FOR UPDATE", (organization_id, actor_user_id, target_user_id))
            profiles = {str(p[1]): p for p in cur.fetchall()}
            target = profiles.get(target_user_id)
            if not target or not target[3]:
                raise NotFound("active_target_member_required")
            cur.execute("UPDATE imt.profiles SET role='admin' WHERE organization_id=%s AND user_id=%s", (organization_id, actor_user_id))
            cur.execute("UPDATE imt.profiles SET role='owner' WHERE organization_id=%s AND user_id=%s", (organization_id, target_user_id))
            self._audit(cur, actor_user_id, organization_id, "ownership_transferred", "profile", target_user_id)
            return {"organization_id": organization_id, "owner_user_id": target_user_id}

    def list_audit(self, actor_user_id: str, organization_id: str, limit: int = 100,
                   offset: int = 0) -> list[dict[str, Any]]:
        limit, offset = max(1, min(int(limit), 200)), max(0, int(offset))
        with self._cursor() as cur:
            self._authorize(cur, actor_user_id, organization_id)
            cur.execute("SELECT id, organization_id, actor_user_id, action, target_type, target_id, result, metadata, correlation_id, created_at FROM imt.audit_events WHERE organization_id=%s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s", (organization_id, limit, offset))
            return _dict_rows(cur)
