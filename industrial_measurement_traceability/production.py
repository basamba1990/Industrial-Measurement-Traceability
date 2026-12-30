"""Production ASGI entrypoint for the IMT P1 FastAPI service.

Run with:
    uvicorn industrial_measurement_traceability.production:app --host 0.0.0.0 --port $PORT

All privileged values are read only from the hosting provider's environment
settings. This module is intentionally bound to the sole approved Supabase
project; a different project URL causes startup to fail closed.
"""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from fastapi.middleware.cors import CORSMiddleware

from .onboarding_postgres import PostgresOnboardingService
from .storage.postgres_onboarding_repository import PostgresOnboardingRepository
from .storage.supabase_repository import SupabaseIMTRepository
from .supabase_api import (
    SupabaseImportService,
    SupabaseTokenVerifier,
    create_supabase_app,
    make_storage_uploader,
)

EXPECTED_SUPABASE_URL = "https://ugiklcufbucfrjwdvzof.supabase.co"


def _first_env(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def _allowed_origins(raw: str) -> list[str]:
    origins = [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]
    if not origins or "*" in origins:
        raise RuntimeError("IMT_CORS_ORIGINS must contain one or more explicit HTTPS origins")
    for origin in origins:
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
            raise RuntimeError("IMT_CORS_ORIGINS entries must be exact HTTPS origins without paths")
    return origins


def create_production_app():
    """Build the live Supabase-backed API from provider-managed secrets."""
    supabase_url = _first_env("IMT_SUPABASE_URL", "SUPABASE_URL").rstrip("/")
    anon_key = _first_env("IMT_SUPABASE_ANON_KEY", "SUPABASE_ANON_KEY")
    db_url = _first_env("IMT_SUPABASE_DB_URL", "DATABASE_URL")
    service_role_key = _first_env(
        "IMT_SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SERVICE_ROLE_KEY"
    )
    cors_value = _first_env("IMT_CORS_ORIGINS")

    missing: list[str] = []
    if not supabase_url:
        missing.append("IMT_SUPABASE_URL")
    if not anon_key:
        missing.append("IMT_SUPABASE_ANON_KEY")
    if not db_url:
        missing.append("IMT_SUPABASE_DB_URL")
    if not service_role_key:
        missing.append("IMT_SUPABASE_SERVICE_ROLE_KEY")
    if not cors_value:
        missing.append("IMT_CORS_ORIGINS")
    if missing:
        raise RuntimeError("Missing required production environment variables: " + ", ".join(missing))

    if supabase_url != EXPECTED_SUPABASE_URL:
        raise RuntimeError("This deployment is restricted to the approved IMT Supabase project")
    origins = _allowed_origins(cors_value)

    repository = SupabaseIMTRepository(db_url)
    onboarding_repository = PostgresOnboardingRepository(db_url)
    verifier = SupabaseTokenVerifier(supabase_url, anon_key)
    storage_uploader = make_storage_uploader(supabase_url, service_role_key)
    service = SupabaseImportService(
        repository,
        verifier,
        storage_uploader=storage_uploader,
    )
    onboarding_service = PostgresOnboardingService(onboarding_repository)
    api = create_supabase_app(service, onboarding_service=onboarding_service)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Organization-Id",
        ],
        max_age=600,
    )
    api.state.imt_onboarding_repository = onboarding_repository
    return api


# Render imports this application object at process start. Missing or invalid
# provider settings therefore prevent the service from accepting traffic.
app = create_production_app()
