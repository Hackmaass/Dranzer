"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DEV_JWT_SECRET = "hackfusion-dev-change-this-secret-before-demo"
DEMO_PASSCODE_MIN_LENGTH = 16


def is_placeholder_secret(value: str) -> bool:
    lowered = (value or "").strip().lower()
    return any(tok in lowered for tok in ("replace-with", "change-this", "your-", "placeholder"))


class Settings(BaseSettings):
    """Runtime settings for the Nivaran backend and agent pipeline."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Nivaran"
    app_env: str = ""
    backend_port: int = 8000
    jwt_secret: str = DEFAULT_DEV_JWT_SECRET
    demo_officer_passcode: str = ""
    officer_token_expire_hours: int = 8
    citizen_token_expire_hours: int = 24
    officer_login_max_attempts: int = 5
    officer_login_window_seconds: int = 300
    trusted_proxy_ips: str = ""
    allowed_origins: str = "http://localhost:5173,http://localhost:8081,http://localhost:19006"

    # Supabase / PostgreSQL
    database_url: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "grievance-attachments"
    require_remote_storage: bool = False

    # Modal GPU Inference & Circuit Breaker (Tier-2 ML / Video / Indic STT)
    modal_ml_endpoint: str = ""
    modal_api_token: str = ""
    modal_timeout_seconds: float = 4.0
    modal_cb_failure_threshold: int = 3
    modal_cb_recovery_seconds: int = 60

    # Google Gemini
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768

    # ElevenLabs TTS
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_model_id: str = "eleven_multilingual_v2"

    # Langfuse Observability
    public_demo_traces: bool = False
    allow_cloud_media: bool = False
    sarvam_api_key: str = ""
    redis_rest_url: str = ""
    redis_rest_token: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Citizen Notifications
    notification_mode: str = "mock"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_template_name: str = "hello_world"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    # Policy & SLA Thresholds
    auto_resolve_confidence_threshold: float = 0.85
    duplicate_similarity_threshold: float = 0.82
    duplicate_time_window_days: int = 14
    sla_sweep_interval_seconds: int = 300

    @property
    def data_dir(self) -> Path:
        return REPO_ROOT / "data"

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def trusted_proxy_ip_set(self) -> set[str]:
        return {ip.strip() for ip in self.trusted_proxy_ips.split(",") if ip.strip()}

    @property
    def has_postgres(self) -> bool:
        return bool(self.database_url.strip())

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def has_elevenlabs(self) -> bool:
        return bool(self.elevenlabs_api_key.strip())

    @property
    def has_remote_storage(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def has_modal(self) -> bool:
        return bool(self.modal_ml_endpoint.strip())

    @property
    def has_langfuse(self) -> bool:
        return bool(self.langfuse_public_key.strip() and self.langfuse_secret_key.strip())

    def is_development_env(self) -> bool:
        return self.app_env.strip().lower() in {"development", "dev", "local"}

    def validate_security_config(self) -> None:
        """Fail closed unless explicit development mode (development, dev, or local) has safe deployed secrets."""
        if self.is_development_env():
            return
        env_label = self.app_env.strip() or "<omitted>"
        secret = (self.jwt_secret or "").strip()
        if (
            not secret
            or secret == DEFAULT_DEV_JWT_SECRET
            or len(secret) < 32
            or is_placeholder_secret(secret)
        ):
            raise RuntimeError(
                f"Unsafe or missing JWT_SECRET for APP_ENV={env_label}. "
                "Set APP_ENV=development for local dev, or configure a random JWT_SECRET (>=32 chars)."
            )
        if self.require_remote_storage and not self.has_remote_storage:
            raise RuntimeError(
                "REQUIRE_REMOTE_STORAGE=true requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY "
                "to prevent ephemeral local /uploads disk exhaustion."
            )
        passcode = (self.demo_officer_passcode or "").strip()
        if passcode and (
            len(passcode) < DEMO_PASSCODE_MIN_LENGTH or is_placeholder_secret(passcode)
        ):
            raise RuntimeError(
                f"Unsafe DEMO_OFFICER_PASSCODE for APP_ENV={env_label}. "
                f"Leave empty to disable officer demo login or configure a random secret (>= {DEMO_PASSCODE_MIN_LENGTH} chars)."
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
