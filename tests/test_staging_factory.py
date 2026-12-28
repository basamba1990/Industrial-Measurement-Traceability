import os
import unittest
from unittest.mock import patch

from industrial_measurement_traceability.staging import (
    STAGING_PROJECT_REF,
    _validate_staging_database_url,
    create_staging_app,
)


class StagingTargetTests(unittest.TestCase):
    def test_accepts_direct_staging_postgres_host(self):
        _validate_staging_database_url(
            f"postgresql://postgres:dummy@db.{STAGING_PROJECT_REF}.supabase.co:5432/postgres"
        )

    def test_accepts_pooler_only_when_username_binds_project_ref(self):
        _validate_staging_database_url(
            f"postgresql://postgres.{STAGING_PROJECT_REF}:dummy@aws-0-eu-west-1.pooler.supabase.com:6543/postgres"
        )

    def test_rejects_production_or_unverifiable_database_target(self):
        with self.assertRaises(RuntimeError):
            _validate_staging_database_url(
                "postgresql://postgres:dummy@db.ugiklcufbucfrjwdvzof.supabase.co:5432/postgres"
            )
        with self.assertRaises(RuntimeError):
            _validate_staging_database_url(
                "postgresql://postgres:dummy@aws-0-eu-west-1.pooler.supabase.com:6543/postgres"
            )

    def test_factory_builds_staging_app_without_service_role_key(self):
        env = {
            "SUPABASE_URL": f"https://{STAGING_PROJECT_REF}.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "public-test-key",
            "IMT_SUPABASE_DB_URL": f"postgresql://postgres:dummy@db.{STAGING_PROJECT_REF}.supabase.co:5432/postgres",
            "IMT_CORS_ORIGINS": "https://staging.example.test",
        }
        with patch.dict(os.environ, env, clear=True):
            app = create_staging_app()
        self.assertEqual(app.state.imt_staging_project_ref, STAGING_PROJECT_REF)
        self.assertIsNotNone(app.state.imt_onboarding_service)
        self.assertIsNotNone(app.state.imt_onboarding_repository)

    def test_factory_rejects_production_supabase_url(self):
        env = {
            "SUPABASE_URL": "https://ugiklcufbucfrjwdvzof.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "public-test-key",
            "IMT_SUPABASE_DB_URL": f"postgresql://postgres:dummy@db.{STAGING_PROJECT_REF}.supabase.co:5432/postgres",
            "IMT_CORS_ORIGINS": "https://staging.example.test",
        }
        with patch.dict(os.environ, env, clear=True), self.assertRaises(RuntimeError):
            create_staging_app()


if __name__ == "__main__":
    unittest.main()
