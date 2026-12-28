import json
import unittest
from unittest.mock import patch

from industrial_measurement_traceability.supabase_api import SupabaseTokenVerifier


class FakeResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _limit):
        return json.dumps(self.payload).encode()


class SupabaseAuthVerifierTests(unittest.TestCase):
    def setUp(self):
        self.verifier = SupabaseTokenVerifier("https://urazzwvqewjtfncvnmtb.supabase.co", "public-key")

    def test_verifies_identity_using_supabase_auth_user_endpoint(self):
        with patch("urllib.request.urlopen", return_value=FakeResponse({"id": "auth-user", "role": "authenticated", "user_metadata": {"organization_id": "attacker-org"}})) as opened:
            self.assertEqual(self.verifier.verify("real-user-access-token"), "auth-user")
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://urazzwvqewjtfncvnmtb.supabase.co/auth/v1/user")
        self.assertEqual(request.get_header("Authorization"), "Bearer real-user-access-token")
        self.assertEqual(request.get_header("Apikey"), "public-key")

    def test_rejects_service_role_identity(self):
        with patch("urllib.request.urlopen", return_value=FakeResponse({"id": "privileged", "role": "service_role"})):
            self.assertIsNone(self.verifier.verify("service-token"))

    def test_email_is_available_only_when_auth_confirms_it(self):
        with patch("urllib.request.urlopen", return_value=FakeResponse({"id": "u", "role": "authenticated", "email": "User@Example.org", "user_metadata": {"email_verified": True}})):
            self.assertIsNone(self.verifier.verified_email_for_token("unconfirmed-token"))
        with patch("urllib.request.urlopen", return_value=FakeResponse({"id": "u", "role": "authenticated", "email": "User@Example.org", "email_confirmed_at": "2026-12-28T00:00:00Z"})):
            self.assertEqual(self.verifier.verified_email_for_token("confirmed-token"), "user@example.org")


if __name__ == "__main__":
    unittest.main()
