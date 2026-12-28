"""FastAPI-facing adapter for the transactional PostgreSQL onboarding repository."""
from __future__ import annotations

from typing import Any, Callable

from fastapi import HTTPException

from .storage.postgres_onboarding_repository import (
    Conflict,
    Forbidden,
    InvalidInput,
    NotFound,
    OnboardingRepositoryError,
    PostgresOnboardingRepository,
)


class PostgresOnboardingService:
    """Translate repository outcomes into the established onboarding HTTP contract."""

    def __init__(self, repository: PostgresOnboardingRepository) -> None:
        self.repository = repository

    @staticmethod
    def _call(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        except Forbidden as exc:
            raise HTTPException(status_code=403, detail={"error": str(exc)}) from exc
        except NotFound as exc:
            raise HTTPException(status_code=404, detail={"error": str(exc)}) from exc
        except Conflict as exc:
            raise HTTPException(status_code=409, detail={"error": str(exc)}) from exc
        except InvalidInput as exc:
            raise HTTPException(status_code=422, detail={"error": str(exc)}) from exc
        except OnboardingRepositoryError as exc:
            raise HTTPException(status_code=500, detail={"error": "onboarding_storage_error"}) from exc

    def organizations_for_user(self, user_id: str) -> list[dict[str, Any]]:
        return self._call(self.repository.organizations_for_user, user_id)

    def search_organizations(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        return self._call(self.repository.search_organizations, query, limit)

    def create_organization_request(self, requester_user_id: str, values: dict[str, Any]) -> dict[str, Any]:
        return self._call(self.repository.create_organization_request, requester_user_id, values)

    def list_organization_requests(self, **kwargs: Any) -> list[dict[str, Any]]:
        return self._call(self.repository.list_organization_requests, **kwargs)

    def cancel_organization_request(self, actor_user_id: str, request_id: str) -> dict[str, Any]:
        return self._call(self.repository.cancel_organization_request, actor_user_id, request_id)

    def decide_organization_request(self, actor_user_id: str, request_id: str, approve: bool, reason: str | None = None) -> dict[str, Any]:
        return self._call(self.repository.decide_organization_request, actor_user_id, request_id, approve=approve, reason=reason)

    def create_membership_request(self, requester_user_id: str, organization_id: str, relationship: str = "") -> dict[str, Any]:
        return self._call(self.repository.create_membership_request, requester_user_id, organization_id, relationship)

    def list_membership_requests(self, **kwargs: Any) -> list[dict[str, Any]]:
        return self._call(self.repository.list_membership_requests, **kwargs)

    def cancel_membership_request(self, actor_user_id: str, request_id: str) -> dict[str, Any]:
        return self._call(self.repository.cancel_membership_request, actor_user_id, request_id)

    def decide_membership_request(self, actor_user_id: str, request_id: str, approve: bool) -> dict[str, Any]:
        return self._call(self.repository.decide_membership_request, actor_user_id, request_id, approve=approve)

    def create_invitation(self, actor_user_id: str, organization_id: str, email: str, role: str = "member", expires_in_days: int = 7) -> dict[str, Any]:
        invitation = self._call(self.repository.create_invitation, actor_user_id, organization_id, email, role, expires_in_days)
        # An outbox row is durable, but email delivery is not configured by this feature.
        return {**invitation, "delivery": "not_configured"}

    def list_invitations(self, actor_user_id: str, verified_email: str | None = None) -> list[dict[str, Any]]:
        return self._call(self.repository.list_invitations, actor_user_id, verified_email=verified_email)

    def revoke_invitation(self, actor_user_id: str, invitation_id: str) -> dict[str, Any]:
        return self._call(self.repository.revoke_invitation, actor_user_id, invitation_id)

    def accept_invitation(self, user_id: str, verified_email: str, token: str) -> dict[str, Any]:
        return self._call(self.repository.accept_invitation, user_id, verified_email, token)

    def list_members(self, actor_user_id: str, organization_id: str) -> list[dict[str, Any]]:
        return self._call(self.repository.list_members, actor_user_id, organization_id)

    def update_member(self, actor_user_id: str, organization_id: str, target_user_id: str, role: str | None = None, is_active: bool | None = None) -> dict[str, Any]:
        return self._call(self.repository.update_member, actor_user_id, organization_id, target_user_id, role=role, is_active=is_active)

    def transfer_ownership(self, actor_user_id: str, organization_id: str, target_user_id: str) -> dict[str, str]:
        return self._call(self.repository.transfer_ownership, actor_user_id, organization_id, target_user_id)

    def list_audit(self, actor_user_id: str, organization_id: str, limit: int = 100) -> list[dict[str, Any]]:
        return self._call(self.repository.list_audit, actor_user_id, organization_id, limit)
