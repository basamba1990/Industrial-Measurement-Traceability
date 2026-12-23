from __future__ import annotations

import importlib
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from industrial_measurement_traceability.storage.supabase_repository import (
    SupabaseIMTRepository,
)


PRODUCTION_ENV = {
    "IMT_SUPABASE_URL": "https://ugiklcufbucfrjwdvzof.supabase.co",
    "IMT_SUPABASE_ANON_KEY": "public-test-key-not-a-secret",
    "IMT_SUPABASE_DB_URL": "postgresql://imt_backend:placeholder@localhost:6543/postgres",
    "IMT_SUPABASE_SERVICE_ROLE_KEY": "server-test-placeholder-not-a-real-key",
    "IMT_CORS_ORIGINS": "https://imt.example.test",
}


class ProductionAppTests(unittest.TestCase):
    def load_production_module(self):
        with patch.dict(os.environ, PRODUCTION_ENV, clear=True):
            module = importlib.import_module(
                "industrial_measurement_traceability.production"
            )
            return importlib.reload(module)

    def test_health_and_database_readiness_routes(self):
        module = self.load_production_module()
        with patch.object(SupabaseIMTRepository, "ping", return_value=None):
            client = TestClient(module.app)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/ready").json()["status"], "ready")

    def test_readiness_hides_database_error_details(self):
        module = self.load_production_module()
        with patch.object(
            SupabaseIMTRepository,
            "ping",
            side_effect=RuntimeError("sensitive-connection-detail"),
        ):
            response = TestClient(module.app).get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive-connection-detail", response.text)
        self.assertEqual(response.json()["detail"]["error"], "database_unavailable")

    def test_cors_accepts_only_explicit_configured_origin(self):
        module = self.load_production_module()
        client = TestClient(module.app)
        allowed = client.options(
            "/api/v1/imports",
            headers={
                "Origin": "https://imt.example.test",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(
            allowed.headers.get("access-control-allow-origin"),
            "https://imt.example.test",
        )
        denied = client.options(
            "/api/v1/imports",
            headers={
                "Origin": "https://attacker.example.test",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertNotEqual(
            denied.headers.get("access-control-allow-origin"),
            "https://attacker.example.test",
        )

    def test_factory_rejects_other_supabase_project_and_wildcard_cors(self):
        module = self.load_production_module()
        with patch.dict(
            os.environ,
            {**PRODUCTION_ENV, "IMT_SUPABASE_URL": "https://other.supabase.co"},
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "approved IMT Supabase project"):
                module.create_production_app()
        with patch.dict(
            os.environ,
            {**PRODUCTION_ENV, "IMT_CORS_ORIGINS": "*"},
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "explicit HTTPS origins"):
                module.create_production_app()

    def test_factory_fails_closed_when_production_secrets_are_missing(self):
        module = self.load_production_module()
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(
                RuntimeError, "Missing required production environment variables"
            ) as raised:
                module.create_production_app()
        self.assertIn("IMT_SUPABASE_DB_URL", str(raised.exception))
        self.assertNotIn("placeholder", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
