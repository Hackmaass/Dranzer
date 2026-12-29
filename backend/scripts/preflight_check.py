"""CI/CD pre-flight check verifying config validation, FastAPI boot, and migration files."""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import DEFAULT_DEV_JWT_SECRET, Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from scripts.run_migrations import discover_migrations  # noqa: E402


def verify_preflight() -> None:
    migrations = discover_migrations()
    if not migrations:
        raise RuntimeError("Expected at least one SQL migration file.")

    # 1. Production mode must fail closed on default JWT_SECRET
    # Check the code, not whichever .env this machine has.
    Settings.model_config["env_file"] = None
    unsafe = Settings(app_env="production", jwt_secret=DEFAULT_DEV_JWT_SECRET, database_url="")
    try:
        unsafe.validate_security_config()
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Production config failed to reject default JWT_SECRET.")

    # 2. Strict remote storage mode must fail closed without Supabase Storage credentials
    missing_storage = Settings(
        app_env="production",
        jwt_secret="ci-preflight-secret-key-at-least-32-characters",
        citizen_identity_pepper="ci-preflight-identity-pepper-at-least-32-chars",
        require_remote_storage=True,
        supabase_url="",
        supabase_service_role_key="",
        database_url="postgresql://preflight.invalid/takrarsathi",
    )
    try:
        missing_storage.validate_security_config()
    except RuntimeError:
        pass
    else:
        raise RuntimeError("REQUIRE_REMOTE_STORAGE=true failed to reject missing Supabase keys.")

    # 3. Valid production settings must instantiate FastAPI app cleanly
    valid = Settings(
        app_env="production",
        jwt_secret="ci-preflight-secret-key-at-least-32-characters",
        citizen_identity_pepper="ci-preflight-identity-pepper-at-least-32-chars",
        demo_officer_passcode="ci-preflight-passcode-16plus",
        database_url="postgresql://preflight.invalid/takrarsathi",
    )
    app = create_app(settings_override=valid)
    openapi_paths = set(app.openapi().get("paths", {}).keys())
    for required_path in ("/api/health", "/api/auth/officer/login", "/api/grievances", "/api/admin/events"):
        if required_path not in openapi_paths:
            raise RuntimeError(f"Missing expected FastAPI route in OpenAPI schema: {required_path}")

    print(
        f"[preflight] OK — {len(migrations)} SQL migration(s), fail-closed security guards, "
        f"and {len(openapi_paths)} OpenAPI endpoints verified."
    )


if __name__ == "__main__":
    verify_preflight()
