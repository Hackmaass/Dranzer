"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
import re

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DEV_JWT_SECRET = "hackfusion-dev-change-this-secret-before-demo"
DEMO_PASSCODE_MIN_LENGTH = 16


def is_placeholder_secret(value: str) -> bool:
    lowered = (value or "").strip().lower()
    return any(tok in lowered for tok in ("replace-with", "change-this", "your-", "placeholder"))


class Settings(BaseSettings):
    """Runtime settings for the Takrarsathi backend and agent pipeline."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Takrarsathi"
    app_env: str = ""
    backend_port: int = 8000
    jwt_secret: str = DEFAULT_DEV_JWT_SECRET
    demo_officer_passcode: str = ""  # The first password of the first officer login, "collector".
    # After a protected report the app offers to tell a public problem on its own. False takes the offer away.
    separate_request_enabled: bool = True
    officer_session_hours: int = 8  # A working day. Then the officer signs in again.
    # A complaint can take weeks, and nobody should lose sight of it because a session ran out.
    citizen_token_expire_hours: int = 24 * 90
    anonymous_token_expire_hours: int = 24 * 90
    officer_login_max_attempts: int = 5  # For one name. A whole office can share one network address.
    officer_login_network_max_attempts: int = 30
    officer_login_window_seconds: int = 300
    citizen_otp_max_attempts: int = 5
    citizen_otp_window_seconds: int = 300
    # Many people share one Wi-Fi or mobile address. The limit for one phone number above stays low.
    citizen_otp_network_max_attempts: int = 30
    anonymous_session_max_requests: int = 100
    anonymous_session_window_seconds: int = 300
    media_upload_max_requests: int = 20
    media_upload_network_max_requests: int = 200
    media_upload_window_seconds: int = 300
    # Calls that spend Gemini, Sarvam or ElevenLabs credit. The network limit is higher because
    # many people can share one address (public Wi-Fi, mobile networks).
    ai_requests_per_user: int = 60  # A person who talks with the helper sends about one message every ten seconds.
    ai_requests_per_network: int = 300
    ai_requests_window_seconds: int = 300
    max_unattached_attachments_per_user: int = 5
    unattached_attachment_ttl_seconds: int = 3600
    stale_claiming_attachment_ttl_seconds: int = 300
    citizen_otp_provider: str = "twilio"
    dev_citizen_mock_otp: str = ""
    citizen_identity_pepper: str = ""
    trusted_proxy_ips: str = ""
    demo_server_url: str = ""  # The second server with made-up cases, e.g. http://demo:8000. Empty: no guided demo.
    public_base_url: str = ""  # e.g. https://api.example.org, needed behind a TLS proxy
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
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_timeout_seconds: float = 20.0
    # All AI calls for one submitted complaint together. When it is used up, the fixed rules take over.
    ai_submission_seconds: float = 25.0
    tts_timeout_seconds: float = 10.0
    embedding_dimensions: int = 768

    # Sarvam speech in and out (Marathi, Hindi, English)
    sarvam_api_key: str = ""
    sarvam_timeout_seconds: float = 12.0

    # The citizen chat. Which model words the replies first ("sarvam" or "gemini"); the other one helps when it is slow.
    chat_writer: str = "sarvam"
    chat_writer_seconds: float = 3.5
    chat_keep_days: int = 90  # A conversation that nobody continued is deleted after this time.

    # Google Maps: names the area of a GPS point. The chat works without it.
    google_maps_api_key: str = ""

    # ElevenLabs TTS
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = "JBFqnCBsd6RMkjVDRZzb"
    elevenlabs_model_id: str = "eleven_multilingual_v2"

    # Optional audio transcription and public directory cache
    allow_cloud_media: bool = False
    redis_rest_url: str = ""
    redis_rest_token: str = ""

    # Langfuse Observability
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    # The address is only needed for another region. Langfuse calls it LANGFUSE_BASE_URL, older versions LANGFUSE_HOST.
    langfuse_base_url: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # Citizen Notifications
    notification_mode: str = "mock"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_template_name: str = "hello_world"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    # The WhatsApp sender at Twilio, for example +14155238886 for its sandbox. Empty: updates go by SMS.
    twilio_whatsapp_from: str = ""
    # Who hears about late and escalated cases, with commas between them.
    supervisor_phones: str = ""
    supervisor_emails: str = ""
    # Without any key: write down which updates would go to the citizen, marked as simulated.
    simulate_updates: bool = False
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: str = ""
    twilio_verify_service_sid: str = ""

    # Phone numbers that may be contacted in live mode, with commas between them: +919812345678,+919876543210.
    # Empty: nobody. The word "everyone" opens it for every number that was checked with a code.
    test_contacts: str = ""

    # Messages that come in (``extensions/channels``). The WhatsApp gateway proves with this secret who it is.
    whatsapp_gateway_secret: str = ""
    # SMS through an own Android phone (textbee.dev). With the key, SMS goes out there and not through Twilio.
    textbee_api_key: str = ""
    textbee_webhook_secret: str = ""
    # Mail to this address of the Gmail account becomes a complaint, for example name+takrar@gmail.com. Empty: no mail is read.
    email_intake_to: str = ""

    # Links in messages.
    citizen_app_url: str = "https://nivaran-nanded.vercel.app"
    dashboard_url: str = "https://nivaran-command-centre.vercel.app"

    # Department work orders by email, from this Gmail address to that one. "Open in Gmail" uses the second one too.
    gmail_address: str = ""
    gmail_app_password: str = ""  # From Google Account, Security, App passwords. Not the normal password.
    work_order_email_to: str = ""

    # Department work-orders to another computer system. It wins over email. Without both ways they stay simulated.
    work_order_webhook_url: str = ""
    work_order_webhook_secret: str = ""

    # Policy & SLA Thresholds
    auto_resolve_confidence_threshold: float = 0.85
    # The Case Officer agent stays with a case after it was filed. Off: the fixed steps of before do that work.
    case_officer: bool = False
    duplicate_similarity_threshold: float = 0.82
    duplicate_time_window_days: int = 14
    sla_sweep_interval_seconds: int = 300
    # How often the official pages of the government schemes are read again. 0: never.
    scheme_watch_hours: float = 6

    @property
    def data_dir(self) -> Path:
        return REPO_ROOT / "Other_Files" / "data"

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
    def has_sarvam(self) -> bool:
        return bool(self.sarvam_api_key.strip()) and not is_placeholder_secret(self.sarvam_api_key)

    @property
    def has_google_maps(self) -> bool:
        return bool(self.google_maps_api_key.strip()) and not is_placeholder_secret(self.google_maps_api_key)

    @property
    def has_elevenlabs(self) -> bool:
        return bool(self.elevenlabs_api_key.strip())

    @property
    def has_remote_storage(self) -> bool:
        return bool(self.supabase_url.strip() and self.supabase_service_role_key.strip())

    @property
    def has_work_order_webhook(self) -> bool:
        return bool(self.work_order_webhook_url.strip() and self.work_order_webhook_secret.strip())

    @property
    def is_live(self) -> bool:
        """May real people outside of the app be contacted?"""
        return self.notification_mode.strip().lower() == "live"

    @property
    def opens_roles(self) -> bool:
        """May the officer page open every role without a password? Only on a computer whose made-up cases stay in memory."""
        return self.is_development_env() and not (self.has_postgres or self.has_remote_storage or self.is_live)

    @property
    def has_twilio_calls(self) -> bool:
        """Twilio needs our public address too: it opens it during the call."""
        return bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_from_number and self.public_base_url)

    @property
    def contacts_everyone(self) -> bool:
        return self.test_contacts.strip().lower() == "everyone"

    def may_contact(self, phone: str) -> bool:
        """In live mode the first phase only reaches the people in TEST_CONTACTS."""
        wanted = re.sub(r"\D", "", phone)[-10:]
        listed = {re.sub(r"\D", "", number)[-10:] for number in re.split(r"[,;\n]", self.test_contacts)}
        return self.contacts_everyone or len(wanted) == 10 and wanted in listed

    @property
    def has_gmail(self) -> bool:
        return all(value.strip() for value in (self.gmail_address, self.gmail_app_password, self.work_order_email_to))

    @property
    def reads_mail(self) -> bool:
        """Reading makes sense only when we may also answer."""
        return self.is_live and all(value.strip() for value in (self.gmail_address, self.gmail_app_password, self.email_intake_to))

    @property
    def has_work_order_email(self) -> bool:
        return self.is_live and self.has_gmail

    @property
    def sends_work_orders(self) -> bool:
        return self.has_work_order_webhook or self.has_work_order_email

    @property
    def has_modal(self) -> bool:
        return bool(self.modal_ml_endpoint.strip())

    @property
    def langfuse_address(self) -> str:
        return (self.langfuse_base_url.strip() or self.langfuse_host.strip()).rstrip("/")

    @property
    def has_langfuse(self) -> bool:
        return bool(self.langfuse_public_key.strip() and self.langfuse_secret_key.strip())

    def is_development_env(self) -> bool:
        return self.app_env.strip().lower() in {"development", "dev", "local"}

    def effective_citizen_pepper(self) -> str:
        """Return HMAC pepper for citizen identity hashing (dev-only fallback in local dev)."""
        pepper = (self.citizen_identity_pepper or "").strip()
        if pepper:
            return pepper
        if self.is_development_env():
            return "nivaran-local-dev-citizen-pepper-only"
        raise RuntimeError("CITIZEN_IDENTITY_PEPPER must be configured outside development mode.")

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
                f"Leave it empty for no first officer login, or use a random secret (>= {DEMO_PASSCODE_MIN_LENGTH} chars)."
            )
        pepper = (self.citizen_identity_pepper or "").strip()
        if (
            not pepper
            or len(pepper) < 32
            or is_placeholder_secret(pepper)
            or pepper == secret
        ):
            raise RuntimeError(
                f"Unsafe or missing CITIZEN_IDENTITY_PEPPER for APP_ENV={env_label}. "
                "Configure a random CITIZEN_IDENTITY_PEPPER (>=32 chars, distinct from JWT_SECRET)."
            )
        if (self.citizen_otp_provider or "").strip().lower() == "mock":
            raise RuntimeError(
                f"Mock citizen OTP provider is forbidden for APP_ENV={env_label}. "
                "Set CITIZEN_OTP_PROVIDER=twilio outside local development."
            )
        for env_key in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
            raw_workers = os.environ.get(env_key, "").strip()
            if not raw_workers:
                continue
            try:
                workers = int(raw_workers)
            except ValueError as exc:
                raise RuntimeError(f"Invalid integer value for {env_key} in APP_ENV={env_label}.") from exc
            if workers > 1:
                raise RuntimeError(
                    f"{env_key}={workers} is unsupported in APP_ENV={env_label} with process-local "
                    "rate limiters; run a single worker (--workers 1) until a shared store is configured."
                )
        if not self.has_postgres:
            raise RuntimeError(
                f"Missing DATABASE_URL for APP_ENV={env_label}. Without it every complaint is lost on a restart."
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
