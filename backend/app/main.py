"""FastAPI entrypoint for Nivaran — Agentic AI Grievance Command Centre."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import psycopg

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.routers.admin import router as admin_router
from app.routers.chat import router as chat_router
from app.routers.grievances import router as grievances_router
from app.routers.media import router as media_router
from app.routers.reference import router as reference_router
from app.routers.webhooks import router as webhooks_router
from app.schemas import (
    CitizenOtpStartRequest,
    CitizenOtpStartResponse,
    CitizenOtpVerifyRequest,
    CitizenStartRequest,
    CitizenStartResponse,
    DemoTokenRequest,
    DemoTokenResponse,
    OfficerLoginRequest,
)
from app.security import (
    OfficerLoginRateLimiter,
    create_access_token,
    extract_client_ip,
    hash_citizen_phone,
    normalize_e164_phone,
    to_auth_uuid,
    officer_department,
    verify_officer_passcode,
)
from app.services import observability
from app.services.ai_client import provider_health
from app.services.idempotency import IdempotencyStore
from app.services.otp_service import CitizenOtpProvider, get_otp_provider
from app.services.request_metrics import RequestLogMiddleware, RequestMetrics
from app.services.sla_service import sweep_open_grievances
from app.services.webhook_service import resume_pending_work_orders


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings_provider = app.dependency_overrides.get(get_settings, get_settings)
    cfg: Settings = settings_provider()
    cfg.validate_security_config()
    repo_provider = app.dependency_overrides.get(get_repo, get_repo)
    repo = repo_provider()
    observability.warm_up(cfg)
    stop_event = asyncio.Event()
    sweeper_task: asyncio.Task[None] | None = None

    async def _sla_sweep_loop() -> None:
        interval = max(5, int(cfg.sla_sweep_interval_seconds))
        wait_seconds = min(10, interval)
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=wait_seconds)
            except asyncio.TimeoutError:
                wait_seconds = interval
                try:
                    await asyncio.to_thread(sweep_open_grievances, repo)
                    await asyncio.to_thread(resume_pending_work_orders, repo, cfg)
                except Exception as exc:
                    # Keep the periodic check alive even if the database is briefly away.
                    logger.error("Periodic check failed (%s)", type(exc).__name__)
                try:
                    await asyncio.to_thread(
                        repo.purge_expired_media_attachments,
                        uploaded_ttl_seconds=cfg.unattached_attachment_ttl_seconds,
                        claiming_ttl_seconds=cfg.stale_claiming_attachment_ttl_seconds,
                    )
                    await asyncio.to_thread(repo.purge_old_chats, days=cfg.chat_keep_days)
                except Exception as exc:
                    logger.error("Cleaning up failed (%s)", type(exc).__name__)

    if int(cfg.sla_sweep_interval_seconds) > 0:
        sweeper_task = asyncio.create_task(_sla_sweep_loop())
    try:
        yield
    finally:
        stop_event.set()
        if sweeper_task is not None:
            sweeper_task.cancel()
            try:
                await sweeper_task
            except asyncio.CancelledError:
                pass
        repo.close()


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    if settings_override is not None:
        settings.validate_security_config()
    login_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.officer_login_max_attempts,
        window_seconds=settings.officer_login_window_seconds,
    )
    citizen_otp_ip_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.citizen_otp_network_max_attempts,
        window_seconds=settings.citizen_otp_window_seconds,
    )
    citizen_otp_phone_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.citizen_otp_max_attempts,
        window_seconds=settings.citizen_otp_window_seconds,
    )
    anonymous_session_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.anonymous_session_max_requests,
        window_seconds=settings.anonymous_session_window_seconds,
    )
    media_upload_ip_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.media_upload_network_max_requests,
        window_seconds=settings.media_upload_window_seconds,
    )
    media_upload_user_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.media_upload_max_requests,
        window_seconds=settings.media_upload_window_seconds,
    )
    app = FastAPI(
        title="Nivaran — Agentic AI Grievance Redressal API",
        version="0.1.0",
        description="HackFusion 4.0 backend powering Citizen Mobile App & Officer Command Centre.",
        lifespan=lifespan,
    )
    app.state.submit_idempotency = IdempotencyStore()
    app.state.outreach_idempotency = IdempotencyStore(ttl_seconds=120)
    app.state.request_metrics = RequestMetrics()
    app.state.ai_user_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.ai_requests_per_user,
        window_seconds=settings.ai_requests_window_seconds,
    )
    app.state.ai_network_limiter = OfficerLoginRateLimiter(
        max_attempts=settings.ai_requests_per_network,
        window_seconds=settings.ai_requests_window_seconds,
    )
    app.state.media_upload_ip_limiter = media_upload_ip_limiter
    app.state.media_upload_user_limiter = media_upload_user_limiter

    @app.exception_handler(RequestValidationError)
    async def _refuse_input(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Without the value itself: it may be private, and some values cannot be written as JSON.
        return JSONResponse(
            status_code=422,
            content={"detail": [{"type": e["type"], "loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]},
        )

    @app.exception_handler(psycopg.DataError)
    async def _refuse_value(_request: Request, _exc: psycopg.DataError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "One of the values is not valid."})

    @app.exception_handler(psycopg.OperationalError)
    async def _database_away(_request: Request, exc: psycopg.OperationalError) -> JSONResponse:
        logger.error("Database unavailable (%s)", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={"detail": "The service is not available right now. Nothing was saved. Please try again soon."},
            headers={"Retry-After": "10"},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-TTS-Provider", "X-TTS-Language"],
    )

    app.add_middleware(RequestLogMiddleware, metrics=app.state.request_metrics)

    app.include_router(reference_router)
    app.include_router(media_router)
    app.include_router(chat_router)
    app.include_router(grievances_router)
    app.include_router(admin_router)
    app.include_router(webhooks_router)

    @app.get("/api/health", tags=["system"])
    def health(
        response: Response,
        cfg: Settings = Depends(get_settings),
        repo: DatabaseRepository = Depends(get_repo),
    ) -> dict:
        try:
            db_status = repo.health_check()
        except psycopg.OperationalError:
            db_status = {"backend": "unavailable"}
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "ok" if response.status_code != 503 else "database unavailable",
            "app": cfg.app_name,
            "env": cfg.app_env,
            "database": db_status,
            "ai_providers": provider_health(),
            "integrations": {
                "postgres": cfg.has_postgres,
                "remote_storage": cfg.has_remote_storage,
                "gemini": cfg.has_gemini,
                "sarvam": cfg.has_sarvam,
                "elevenlabs": cfg.has_elevenlabs,
                "langfuse": cfg.has_langfuse,
                "modal": cfg.has_modal,
                "work_order_webhook": cfg.has_work_order_webhook,
                "notification_mode": cfg.notification_mode,
            },
        }

    def _issue_anonymous_citizen_response(cfg: Settings) -> DemoTokenResponse:
        # Always mint a fresh server UUID; never trust client-supplied user_id, phone, or name.
        anon_uid = str(uuid.uuid4())
        token = create_access_token(
            user_id=anon_uid,
            role="citizen",
            auth_type="anonymous",
            display_name="Anonymous Citizen",
            phone=None,
            settings=cfg,
            expires_hours=cfg.anonymous_token_expire_hours,
        )
        return DemoTokenResponse(
            access_token=token,
            role="citizen",
            display_name="Anonymous Citizen",
            auth_type="anonymous",
            is_anonymous=True,
        )

    @app.post("/api/auth/citizen/otp/start", response_model=CitizenOtpStartResponse, tags=["auth"])
    def start_citizen_otp(
        body: CitizenOtpStartRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
        otp_provider: CitizenOtpProvider = Depends(get_otp_provider),
    ) -> CitizenOtpStartResponse:
        """Initiate SMS OTP verification via Twilio Verify without leaking account existence."""
        try:
            e164_phone = normalize_e164_phone(body.phone)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

        client_ip = extract_client_ip(request, cfg)
        phone_hash = hash_citizen_phone(e164_phone, cfg)
        ip_key = f"start:{client_ip}"
        phone_key = f"start:{phone_hash}"

        # Atomically check & reserve both IP and phone buckets to eliminate concurrent bypass windows.
        allowed, retry_after = OfficerLoginRateLimiter.check_and_record_pair(
            citizen_otp_ip_limiter, ip_key, citizen_otp_phone_limiter, phone_key
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many OTP requests. Please wait before requesting another code.",
                headers={"Retry-After": str(retry_after)},
            )

        otp_provider.start_verification(e164_phone)
        return CitizenOtpStartResponse(
            status="pending",
            message="If the phone number is valid, a verification code has been sent.",
        )

    @app.post("/api/auth/citizen/start", response_model=CitizenStartResponse, tags=["auth"])
    def start_citizen(
        body: CitizenStartRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
        otp_provider: CitizenOtpProvider = Depends(get_otp_provider),
    ) -> CitizenStartResponse:
        """Ask for a code when this server can send one. If not, let the person in with a new, empty identity."""
        if otp_provider.is_ready():
            try:
                start_citizen_otp(CitizenOtpStartRequest(phone=body.phone), request, cfg, otp_provider)
                return CitizenStartResponse(status="code_sent")
            except HTTPException as exc:
                if exc.status_code not in {status.HTTP_400_BAD_REQUEST, status.HTTP_503_SERVICE_UNAVAILABLE}:
                    raise  # Not a phone number, or too many tries.
                logger.warning("No code could be sent (%s). The person starts with an unchecked number.", exc.status_code)
        try:
            contact_phone = normalize_e164_phone(body.phone)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        allowed, retry_after = anonymous_session_limiter.consume_attempt(f"anon:{extract_client_ip(request, cfg)}")
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many new sessions. Please wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )
        display_name = (body.name or "").strip() or "Citizen"
        token = create_access_token(
            user_id=str(uuid.uuid4()),
            role="citizen",
            auth_type="unverified",
            display_name=display_name,
            contact_phone=contact_phone,
            settings=cfg,
            expires_hours=cfg.citizen_token_expire_hours,
        )
        return CitizenStartResponse(
            status="signed_in",
            session=DemoTokenResponse(
                access_token=token, role="citizen", display_name=display_name, auth_type="unverified", is_anonymous=False
            ),
        )

    @app.post("/api/auth/citizen/otp/verify", response_model=DemoTokenResponse, tags=["auth"])
    def verify_citizen_otp(
        body: CitizenOtpVerifyRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
        repo: DatabaseRepository = Depends(get_repo),
        otp_provider: CitizenOtpProvider = Depends(get_otp_provider),
    ) -> DemoTokenResponse:
        """Verify Twilio SMS OTP, resolve/create persistent citizen account, and issue JWT."""
        try:
            e164_phone = normalize_e164_phone(body.phone)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

        code = body.code.strip()
        if not code:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Verification code is required.",
            )

        client_ip = extract_client_ip(request, cfg)
        phone_hash = hash_citizen_phone(e164_phone, cfg)
        ip_key = f"verify:{client_ip}"
        phone_key = f"verify:{phone_hash}"

        # Reserve brute-force verification attempt atomically before contacting upstream provider.
        allowed, retry_after = OfficerLoginRateLimiter.check_and_record_pair(
            citizen_otp_ip_limiter, ip_key, citizen_otp_phone_limiter, phone_key
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed verification attempts. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )

        approved = otp_provider.check_verification(e164_phone, code)
        if not approved:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired verification code.",
            )

        citizen_otp_ip_limiter.reset(ip_key)
        citizen_otp_phone_limiter.reset(phone_key)

        candidates: list[str] = [to_auth_uuid(f"citizen-{e164_phone}")]
        if e164_phone.startswith("+91") and len(e164_phone) == 13:
            candidates.append(to_auth_uuid(f"citizen-{e164_phone.removeprefix('+91')}"))

        auth_user_id = repo.get_or_create_citizen_account(
            phone_lookup_hash=phone_hash,
            verified_e164_phone=e164_phone,
            legacy_candidate_ids=tuple(candidates),
        )
        display_name = (body.name or "").strip() or "Verified Citizen"
        token = create_access_token(
            user_id=auth_user_id,
            role="citizen",
            auth_type="registered",
            display_name=display_name,
            phone=e164_phone,
            settings=cfg,
            expires_hours=cfg.citizen_token_expire_hours,
        )
        return DemoTokenResponse(
            access_token=token,
            role="citizen",
            display_name=display_name,
            auth_type="registered",
            is_anonymous=False,
        )

    @app.post("/api/auth/citizen/anonymous", response_model=DemoTokenResponse, tags=["auth"])
    def issue_anonymous_citizen_session(
        request: Request,
        cfg: Settings = Depends(get_settings),
    ) -> DemoTokenResponse:
        """Issue an ephemeral, server-minted anonymous citizen session JWT."""
        client_ip = extract_client_ip(request, cfg)
        allowed, retry_after = anonymous_session_limiter.consume_attempt(f"anon:{client_ip}")
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many anonymous session requests. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )
        return _issue_anonymous_citizen_response(cfg)

    @app.post("/api/auth/demo-token", response_model=DemoTokenResponse, tags=["auth"])
    def issue_demo_token(
        body: DemoTokenRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
    ) -> DemoTokenResponse:
        if body.role != "citizen":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Officer authentication requires POST /api/auth/officer-login with valid credentials.",
            )
        client_ip = extract_client_ip(request, cfg)
        allowed, retry_after = anonymous_session_limiter.consume_attempt(f"anon:{client_ip}")
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many anonymous session requests. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )
        # Legacy compatibility: ignore client-supplied user_id, phone, and name to prevent impersonation.
        return _issue_anonymous_citizen_response(cfg)

    @app.post("/api/auth/officer-login", response_model=DemoTokenResponse, tags=["auth"])
    def login_officer(
        body: OfficerLoginRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
        repo: DatabaseRepository = Depends(get_repo),
    ) -> DemoTokenResponse:
        """The passcode decides who this is: one department's desk, or the district supervisor."""
        if not cfg.demo_officer_passcode.strip() and not cfg.department_passcodes:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Officer demo authentication is not configured on the server.",
            )
        client_ip = extract_client_ip(request, cfg)
        allowed, retry_after = login_limiter.consume_attempt(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed officer login attempts. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )
        department_id = officer_department(body.passcode, cfg)
        department = repo.get_department(department_id) if department_id else None
        if not department and not verify_officer_passcode(body.passcode, cfg):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid officer passcode.",
            )
        login_limiter.reset(client_ip)
        name = f"{department['department_name']} officer" if department else "District Duty Officer"
        token = create_access_token(
            user_id=f"officer-{department['department_id']}" if department else "officer-demo-01",
            role="officer",
            auth_type="officer",
            display_name=name,
            department_id=department["department_id"] if department else None,
            settings=cfg,
            expires_hours=cfg.officer_token_expire_hours,
        )
        return DemoTokenResponse(
            access_token=token,
            role="officer",
            display_name=name,
            auth_type="officer",
            is_anonymous=False,
        )

    return app


app = create_app()
