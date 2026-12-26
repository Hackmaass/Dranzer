"""FastAPI entrypoint for Nivaran — Agentic AI Grievance Command Centre."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import uuid

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from app.services.routing import RoutingUnavailable

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.routers.admin import router as admin_router
from app.routers.grievances import router as grievances_router
from app.routers.media import router as media_router
from app.routers.reference import router as reference_router
from app.schemas import DemoTokenRequest, DemoTokenResponse, OfficerLoginRequest
from app.security import (
    OfficerLoginRateLimiter,
    create_access_token,
    extract_client_ip,
    verify_officer_passcode,
)
from app.services.sla_service import sweep_open_grievances


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings_provider = app.dependency_overrides.get(get_settings, get_settings)
    cfg: Settings = settings_provider()
    cfg.validate_security_config()
    repo_provider = app.dependency_overrides.get(get_repo, get_repo)
    repo = repo_provider()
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
                except Exception:
                    # Keep periodic watchdog alive even if a transient DB poll fails.
                    pass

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
    app = FastAPI(
        title="Nivaran — Agentic AI Grievance Redressal API",
        version="0.1.0",
        description="HackFusion 4.0 backend powering Citizen Mobile App & Officer Command Centre.",
        lifespan=lifespan,
    )

    @app.exception_handler(RoutingUnavailable)
    async def unavailable_route(_request: Request, _exc: RoutingUnavailable):
        return JSONResponse(status_code=503, content={"detail": "Routing directory unavailable. Save the draft and retry."})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-TTS-Provider", "X-TTS-Language"],
    )

    upload_dir = Path("uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")

    app.include_router(reference_router)
    app.include_router(media_router)
    app.include_router(grievances_router)
    app.include_router(admin_router)

    @app.get("/api/health", tags=["system"])
    def health(
        cfg: Settings = Depends(get_settings),
        repo: DatabaseRepository = Depends(get_repo),
    ) -> dict:
        db_status = repo.health_check()
        return {
            "status": "ok",
            "app": cfg.app_name,
            "env": cfg.app_env,
            "database": db_status,
            "integrations": {
                "postgres": cfg.has_postgres,
                "remote_storage": cfg.has_remote_storage,
                "gemini": cfg.has_gemini,
                "elevenlabs": cfg.has_elevenlabs,
                "langfuse": cfg.has_langfuse,
                "modal": cfg.has_modal,
                "notification_mode": cfg.notification_mode,
            },
        }

    @app.post("/api/auth/demo-token", response_model=DemoTokenResponse, tags=["auth"])
    def issue_demo_token(
        body: DemoTokenRequest,
        cfg: Settings = Depends(get_settings),
    ) -> DemoTokenResponse:
        if body.role != "citizen":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Officer authentication requires POST /api/auth/officer-login with valid credentials.",
            )
        # shortcut: WP-01B will replace deterministic citizen demo identity with verified ownership
        uid = body.user_id or f"citizen-{uuid.uuid4().hex[:8]}"
        name = body.name or "Nanded Citizen"
        token = create_access_token(
            user_id=uid,
            role="citizen",
            display_name=name,
            phone=body.phone,
            settings=cfg,
            expires_hours=cfg.citizen_token_expire_hours,
        )
        return DemoTokenResponse(access_token=token, role="citizen", display_name=name)

    @app.post("/api/auth/officer-login", response_model=DemoTokenResponse, tags=["auth"])
    def login_officer(
        body: OfficerLoginRequest,
        request: Request,
        cfg: Settings = Depends(get_settings),
    ) -> DemoTokenResponse:
        """Issue a server-controlled officer JWT only after verifying DEMO_OFFICER_PASSCODE."""
        client_ip = extract_client_ip(request, cfg)
        allowed, retry_after = login_limiter.check_allowed(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed officer login attempts. Please wait before retrying.",
                headers={"Retry-After": str(retry_after)},
            )
        if not cfg.demo_officer_passcode.strip():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Officer demo authentication is not configured on the server.",
            )
        if not verify_officer_passcode(body.passcode, cfg):
            login_limiter.record_failure(client_ip)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid officer passcode.",
            )
        login_limiter.reset(client_ip)
        token = create_access_token(
            user_id="officer-demo-01",
            role="officer",
            display_name="District Duty Officer",
            settings=cfg,
            expires_hours=cfg.officer_token_expire_hours,
        )
        return DemoTokenResponse(
            access_token=token,
            role="officer",
            display_name="District Duty Officer",
        )

    return app


app = create_app()
