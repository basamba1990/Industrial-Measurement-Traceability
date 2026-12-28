import unittest

from fastapi.testclient import TestClient

from industrial_measurement_traceability.onboarding_postgres import PostgresOnboardingService
from industrial_measurement_traceability.storage.postgres_onboarding_repository import Forbidden
from industrial_measurement_traceability.storage.memory_repository import MemoryIMTRepository
from industrial_measurement_traceability.supabase_api import (
    StaticTokenVerifier,
    SupabaseImportService,
    create_supabase_app,
)


class FakeOnboardingRepository:
    def __init__(self):
        self.last_requester = None

    def create_organization_request(self, requester_user_id, values):
        self.last_requester = requester_user_id
        return {"requester_user_id": requester_user_id, "name": values["name"], "status": "pending"}

    def organizations_for_user(self, user_id):
        self.last_requester = user_id
        return [{"id": "org-a", "name": "A"}]

    def list_members(self, actor_user_id, organization_id):
        raise Forbidden("organization_access_denied")


class PersistentOnboardingApiTests(unittest.TestCase):
    def setUp(self):
        self.repository = FakeOnboardingRepository()
        self.onboarding = PostgresOnboardingService(self.repository)
        verifier = StaticTokenVerifier({"valid-user-token": "user-123"})
        import_service = SupabaseImportService(MemoryIMTRepository(), verifier)
        app = create_supabase_app(import_service, onboarding_service=self.onboarding)
        self.client = TestClient(app)

    def test_bearer_principal_is_used_and_tenant_header_is_not_identity(self):
        payload = {
            "name": "Research Lab",
            "organization_type": "laboratory",
            "country": "FR",
            "city": "Paris",
            "industry": "metrology",
            "professional_email": "lab@example.org",
            "requester_name": "A User",
            "requester_title": "Director",
        }
        response = self.client.post(
            "/api/v1/onboarding/organization-requests",
            headers={"Authorization": "Bearer valid-user-token", "X-Organization-Id": "forged-org"},
            json=payload,
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["requester_user_id"], "user-123")
        self.assertEqual(self.repository.last_requester, "user-123")

    def test_missing_bearer_is_rejected_before_repository_call(self):
        response = self.client.get("/api/v1/onboarding/organizations")
        self.assertEqual(response.status_code, 401)
        self.assertIsNone(self.repository.last_requester)

    def test_repository_organization_denial_is_returned_as_403(self):
        response = self.client.get(
            "/api/v1/onboarding/members?organization_id=other-org",
            headers={"Authorization": "Bearer valid-user-token"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["error"], "organization_access_denied")


if __name__ == "__main__":
    unittest.main()
