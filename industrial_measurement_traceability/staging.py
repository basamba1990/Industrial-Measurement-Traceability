"""Fail-closed ASGI factory for the dedicated IMT staging project only."""
from __future__ import annotations

import os
from urllib.parse import unquote, urlsplit

from fastapi.middleware.cors import CORSMiddleware

from .onboarding_postgres import PostgresOnboardingService
from .storage.postgres_onboarding_repository import PostgresOnboardingRepository
from .storage.supabase_repository import SupabaseIMTRepository
from .supabase_api import (
    SupabaseImportService,
    SupabaseTokenVerifier,
    create_supabase_app,
)

STAGING_PROJECT_REF = "urazzwvqewjtfncvnmtb"
STAGING_SUPABASE_URL = f"https://{STAGING_PROJECT_REF}.supabase.co"


def _first_env(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def _validate_staging_database_url(database_url: str) -> None:
    """Reject non-Postgres and any database target not provably tied to staging."""
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
        raise RuntimeError("A PostgreSQL URL for IMT staging is required")
    hostname = (parsed.hostname or "").lower()
    username = unquote(parsed.username or "").lower()
    direct_host = hostname == f"db.{STAGING_PROJECT_REF}.supabase.co"
    pooler_host = hostname.endswith(".pooler.supabase.com") and STAGING_PROJECT_REF in username
    if not (direct_host or pooler_host):
        raise RuntimeError("Database target is not verifiably the approved IMT staging project")


def _allowed_origins(raw: str) -> list[str]:
    origins = [part.strip().rstrip("/") for part in raw.split(",") if part.strip()]
    if not origins or "*" in origins:
        raise RuntimeError("IMT_CORS_ORIGINS must contain explicit HTTPS origins")
    for origin in origins:
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
            raise RuntimeError("IMT_CORS_ORIGINS entries must be exact HTTPS origins without paths")
    return origins


def create_staging_app():
    """Build the staging API; it never accepts production URLs or requires service_role."""
    supabase_url = _first_env("IMT_SUPABASE_URL", "SUPABASE_URL").rstrip("/")
    public_key = _first_env(
        "IMT_SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_PUBLISHABLE_KEY",
        "IMT_SUPABASE_ANON_KEY",
        "SUPABASE_ANON_KEY",
    )
    database_url = _first_env("IMT_SUPABASE_DB_URL", "DATABASE_URL")
    cors_value = _first_env("IMT_CORS_ORIGINS")
    if supabase_url != STAGING_SUPABASE_URL:
        raise RuntimeError("This staging application is restricted to the approved IMT staging project")
    if not public_key:
        raise RuntimeError("A staging Supabase publishable/anon key is required for JWT verification")
    if not database_url:
        raise RuntimeError("IMT_SUPABASE_DB_URL or DATABASE_URL is required for persistent staging")
    _validate_staging_database_url(database_url)
    origins = _allowed_origins(cors_value)

    repository = SupabaseIMTRepository(database_url)
    onboarding_repository = PostgresOnboardingRepository(database_url)
    verifier = SupabaseTokenVerifier(supabase_url, public_key)
    service = SupabaseImportService(repository, verifier, storage_uploader=None)
    onboarding_service = PostgresOnboardingService(onboarding_repository)
    api = create_supabase_app(service, onboarding_service=onboarding_service)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Organization-Id"],
        max_age=600,
    )
    api.state.imt_staging_project_ref = STAGING_PROJECT_REF
    api.state.imt_onboarding_repository = onboarding_repository
    return api
