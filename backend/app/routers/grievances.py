"""Grievance intake-draft, confirmed LangGraph submission, tracking, and dispute routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hmac
from typing import Any, Literal
import uuid

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, Request, Response, status

from app.agents.graph import run_grievance_pipeline
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import (
    AssignUpdateRequest,
    CategoryCorrectionRequest,
    CitizenNotifyRequest,
    DisputeRequest,
    GrievanceOut,
    GrievanceSubmitRequest,
    IntakeDraftRequest,
    IntakeDraftResponse,
    StatusUpdateRequest,
)
from app.security import (
    AuthenticatedUser,
    generate_anon_alias,
    get_current_user,
    limit_ai_use,
    require_citizen,
    require_grievance_owner,
    require_grievance_reader,
    require_officer,
    scrub_pii,
    twilio_signature,
    to_auth_uuid,
)
from app.services.audit_service import record_audit_event
from app.services.embedding_service import EmbeddingService
from app.services.event_bus import get_event_bus
from app.services.gemini_service import GeminiService
from app.services.geo_service import resolve_location_with_privacy
from app.services.idempotency import IdempotencyStore
from app.services.media_service import ALLOWED_IMAGE_TYPES
from app.services.routing_service import (
    FALLBACK_CATEGORY_ID,
    alleges_corruption,
    authorize_route,
    screen_safety,
    sign_draft,
    signed_confidence,
)
from app.services.notification_service import (
    dispatch_citizen_notification,
    dispatch_custom_outreach,
)

from app.services.webhook_service import dispatch_department_work_order

router = APIRouter(prefix="/api/grievances", tags=["grievances"])


def _resolve_owned_attachment(
    repo: DatabaseRepository,
    attachment_id: str,
    user: AuthenticatedUser,
    *,
    claim: bool = False,
) -> dict[str, Any]:
    """Validate attachment existence, uploader ownership, and unattached state."""
    owner_uuid = to_auth_uuid(user.user_id)
    if claim:
        claim_state, attachment = repo.claim_media_attachment(
            attachment_id, uploader_auth_user_id=owner_uuid
        )
        if claim_state == "NOT_FOUND":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found."
            )
        if claim_state == "FORBIDDEN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: attachment belongs to another user.",
            )
        if claim_state != "OK" or attachment is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Attachment is already linked to a grievance.",
            )
        return attachment

    attachment = repo.get_media_attachment(attachment_id)
    if not attachment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found."
        )
    if str(attachment["uploader_auth_user_id"]) != owner_uuid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: attachment belongs to another user.",
        )
    if attachment.get("status") != "UPLOADED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attachment is already linked to a grievance.",
        )
    return attachment


@router.post(
    "/intake-draft",
    response_model=IntakeDraftResponse,
    dependencies=[Depends(limit_ai_use)],
)
def create_intake_draft(
    body: IntakeDraftRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> IntakeDraftResponse:
    """Parse text/audio/image into a structured draft requiring citizen confirmation."""
    if body.image_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Direct image_url values are not accepted; upload via POST /api/media/upload and pass attachment_id.",
        )
    if not body.complaint_text.strip() and not body.audio_base64 and not body.attachment_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide complaint text, spoken audio, or an uploaded photo.",
        )

    categories = repo.get_categories()
    gemini = GeminiService(cfg)
    img_bytes: bytes | None = None
    img_mime: str | None = None
    if body.attachment_id:
        attachment = _resolve_owned_attachment(repo, body.attachment_id, user, claim=False)
        img_bytes = repo.read_attachment_bytes(
            attachment["storage_backend"], attachment["object_key"]
        )
        if img_bytes is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment content could not be retrieved.",
            )
        img_mime = str(attachment["content_type"])

    analysis = gemini.analyze_intake(
        complaint_text=body.complaint_text,
        categories=categories,
        taluka=body.taluka,
        locality=body.locality,
        language=body.language,
        audio_base64=body.audio_base64,
        audio_mime_type=body.audio_mime_type,
        image_bytes=img_bytes,
        image_mime_type=img_mime,
    )

    transcript = str(analysis.get("transcript_text") or scrub_pii(body.complaint_text))
    english = str(analysis.get("english_complaint_text") or transcript)
    cat = repo.get_category(str(analysis.get("suggested_category_id"))) or repo.get_category(
        FALLBACK_CATEGORY_ID
    )
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Category Master is not loaded."
        )
    if not (cat["sensitive"] or cat["identity_hiding"]):
        safety = screen_safety(f"{transcript}\n{english}", categories)
        if safety:
            cat = repo.get_category(safety.category_id) or cat
    hide_identity = bool(
        cat["identity_hiding"]
        or body.anonymous
        or user.is_anonymous
        or user.auth_type == "anonymous"
    )
    conf_score = float(analysis.get("confidence_score", 0.85))
    geo = resolve_location_with_privacy(
        taluka=body.taluka,
        locality=body.locality,
        geo_lat=body.geo_lat,
        geo_lng=body.geo_lng,
        hide_identity=hide_identity,
    )

    english_text = english
    summary_text = str(analysis.get("ai_summary") or cat["subcategory"])
    if hide_identity:
        known_phones = [user.phone] if user.phone else []
        transcript = scrub_pii(transcript, known_phones=known_phones)
        english_text = scrub_pii(english_text, known_phones=known_phones)
        summary_text = scrub_pii(summary_text, known_phones=known_phones)

    return IntakeDraftResponse(
        detected_language=str(analysis.get("detected_language", "en")),
        transcript_text=transcript,
        english_complaint_text=english_text,
        suggested_category_id=cat["category_id"],
        suggested_category=cat["category"],
        suggested_subcategory=cat["subcategory"],
        broad_location_taluka=geo.taluka,
        broad_location_locality=geo.locality,
        geo_lat=geo.geo_lat,
        geo_lng=geo.geo_lng,
        urgency=str(analysis.get("urgency") or cat["default_priority"]),  # type: ignore[arg-type]
        sentiment=str(analysis.get("sentiment") or "Concerned"),
        confidence_score=conf_score,
        missing_details=list(analysis.get("missing_details") or []),
        ai_summary=summary_text,
        ai_image_assessment=analysis.get("ai_image_assessment"),
        requires_human_review_preview=bool(
            cat["sensitive"]
            or cat["identity_hiding"]
            or not cat["auto_resolution_allowed"]
            or conf_score < cfg.auto_resolve_confidence_threshold
            or alleges_corruption(f"{transcript}\n{english}")
        ),
        identity_hiding_preview=hide_identity,
        draft_token=sign_draft(
            user_id=user.user_id,
            raw_text=transcript,
            english_text=english_text,
            category_id=cat["category_id"],
            confidence=conf_score,
            secret=cfg.jwt_secret,
        ),
    )


@router.post("", response_model=GrievanceOut, status_code=status.HTTP_201_CREATED)
def submit_confirmed_grievance(
    body: GrievanceSubmitRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=100),
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Create one ticket. The same Idempotency-Key from the same citizen returns the same ticket."""
    if not idempotency_key:
        return _create_grievance(body, user, cfg, repo)
    created: list[dict] = []

    def create() -> str:
        created.append(_create_grievance(body, user, cfg, repo))
        return str(created[0]["grievance_id"])

    store: IdempotencyStore = request.app.state.submit_idempotency
    grievance_id, _ = store.run(user.user_id, idempotency_key, create)
    if created:
        return created[0]
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    return existing


def _create_grievance(
    body: GrievanceSubmitRequest,
    user: AuthenticatedUser,
    cfg: Settings,
    repo: DatabaseRepository,
) -> dict:
    """Confirm citizen draft, isolate PII in citizen_vault, and run LangGraph pipeline."""
    if not body.confirmed_by_citizen:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Citizen confirmation gate required before creating a ticket.",
        )
    if body.image_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Direct image_url values are not accepted; supply attachment_id from /api/media/upload.",
        )

    cat = repo.get_category(body.category_id)
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown category_id: {body.category_id}",
        )

    # The app's category and confidence are hints; the server decides what the policy gate sees.
    categories = repo.get_categories()
    english_text = body.english_complaint_text
    verified = signed_confidence(
        body.draft_token,
        user_id=user.user_id,
        raw_text=body.raw_complaint_text,
        english_text=english_text,
        category_id=cat["category_id"],
        secret=cfg.jwt_secret,
    )
    gemini = GeminiService(cfg)
    if verified is None and cfg.has_gemini:
        # Edited text, a changed category, or an older app: read the final text again on the server.
        fresh = gemini.analyze_intake(
            complaint_text=body.raw_complaint_text,
            categories=categories,
            taluka=body.broad_location_taluka,
            locality=body.broad_location_locality,
        )
        english_text = str(fresh.get("english_complaint_text") or english_text)
        if fresh["suggested_category_id"] == cat["category_id"]:
            verified = float(fresh["confidence_score"])
    route = authorize_route(
        raw_text=body.raw_complaint_text,
        english_text=f"{body.english_complaint_text}\n{english_text}",
        category=cat,
        categories=categories,
        verified_confidence=verified,
    )
    cat = repo.get_category(route.category_id) or cat

    claimed_attachment = (
        _resolve_owned_attachment(repo, body.attachment_id, user, claim=True)
        if body.attachment_id
        else None
    )

    try:
        alias = generate_anon_alias()
        hide_pii = bool(
            cat["identity_hiding"]
            or body.anonymous
            or user.is_anonymous
            or user.auth_type == "anonymous"
        )
        effective_hide = hide_pii
        # Authoritative verified phone comes solely from the server-verified JWT claim, never client payload.
        verified_phone = None if hide_pii else user.phone
        generic_names = {"Anonymous Citizen", "Verified Citizen", "Citizen"}
        display_name_pii = (
            None if user.display_name in generic_names else user.display_name
        )
        vault_id = str(uuid.uuid4())
        vault_payload = {
            "vault_id": vault_id,
            "auth_user_id": to_auth_uuid(user.user_id),
            "anonymized_alias": alias,
            "full_name": None if hide_pii else (body.citizen_name or display_name_pii),
            "phone": verified_phone,
            "email": None if hide_pii else body.citizen_email,
            "precise_address": None if hide_pii else body.precise_address,
            "precise_lat": None if hide_pii else body.geo_lat,
            "precise_lng": None if hide_pii else body.geo_lng,
        }

        known_names = [n for n in [body.citizen_name, display_name_pii] if n]
        known_phones = [
            p
            for p in [verified_phone, None if user.is_anonymous else user.phone, body.citizen_phone]
            if p
        ]
        known_emails = [e for e in [body.citizen_email] if e]

        scrubbed_raw = scrub_pii(
            body.raw_complaint_text,
            known_names=known_names,
            known_phones=known_phones,
            known_emails=known_emails,
        )
        scrubbed_en = scrub_pii(
            english_text,
            known_names=known_names,
            known_phones=known_phones,
            known_emails=known_emails,
        )

        grievance_id = repo.next_grievance_id()
        grievance_media_url = (
            f"/api/grievances/{grievance_id}/media/before" if claimed_attachment else None
        )
        embedder = EmbeddingService(cfg)

        final_state = run_grievance_pipeline(
            repo=repo,
            settings=cfg,
            gemini=gemini,
            embedder=embedder,
            initial_state={
                "grievance_id": grievance_id,
                "vault_id": vault_id,
                "vault_payload": vault_payload,
                "attachment_id": claimed_attachment["attachment_id"] if claimed_attachment else None,
                "anonymized_alias": alias,
                "citizen_phone": verified_phone,
                "citizen_email": None if hide_pii else body.citizen_email,
                "anonymous": effective_hide,
                "original_language": body.original_language,
                "raw_complaint_text": scrubbed_raw,
                "english_complaint_text": scrubbed_en,
                "category_id": cat["category_id"],
                "broad_location_taluka": body.broad_location_taluka,
                "broad_location_locality": body.broad_location_locality,
                "geo_lat": body.geo_lat,
                "geo_lng": body.geo_lng,
                "image_url": grievance_media_url,
                "ai_image_assessment": body.ai_image_assessment,
                "audio_base64": body.audio_base64,
                "audio_mime_type": body.audio_mime_type,
                "sentiment": body.sentiment,
                "confidence_score": route.confidence,
                "safety_hold_reason": route.hold_reason,
            },
        )
    except Exception:
        if claimed_attachment:
            repo.release_media_attachment_claim(claimed_attachment["attachment_id"])
        raise

    persisted = final_state["persisted_grievance"]
    get_event_bus().publish_grievance_event(
        "grievance_created",
        persisted,
        f"New citizen grievance {persisted['grievance_id']} ({persisted['broad_location_taluka']}) logged.",
    )
    return persisted


@router.get("/{grievance_id}/media/{kind}")
def get_grievance_media(
    grievance_id: str,
    kind: Literal["before", "after"],
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """Serve authenticated complaint evidence bytes for the owning citizen or officers."""
    grievance = repo.get_grievance(grievance_id)
    if not grievance:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    vault = repo.get_citizen_vault(str(grievance["vault_id"])) if grievance.get("vault_id") else None
    require_grievance_reader(user, vault)

    attachment = repo.get_grievance_media_attachment(grievance_id, kind)
    if not attachment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence media not found")

    data = repo.read_attachment_bytes(
        str(attachment.get("storage_backend") or ""),
        str(attachment.get("object_key") or ""),
    )
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence media content not found",
        )

    media_type = str(attachment.get("content_type") or "")
    if media_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid stored media content type",
        )

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/my", response_model=list[GrievanceOut])
def list_my_grievances(
    citizen: AuthenticatedUser = Depends(require_citizen),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Return tickets submitted by the authenticated citizen."""
    return repo.list_grievances_by_auth_user(to_auth_uuid(citizen.user_id))


@router.get("/{grievance_id}", response_model=GrievanceOut)
def get_grievance_detail(
    grievance_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return a single ticket for the owning citizen or an officer."""
    row = repo.get_grievance(grievance_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    vault = repo.get_citizen_vault(str(row["vault_id"])) if row.get("vault_id") else None
    require_grievance_reader(user, vault)
    row["anonymized_alias"] = vault.get("anonymized_alias") if vault else None
    return row


@router.patch("/{grievance_id}/assign", response_model=GrievanceOut)
def assign_grievance(
    grievance_id: str,
    body: AssignUpdateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Reassign department or duty officer and record HUMAN_OFFICER audit trail."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")

    target_dept_id = body.department_id or existing["department_id"]
    dept = repo.get_department(target_dept_id)
    if not dept:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department_id")

    updated = repo.update_grievance(
        grievance_id,
        {
            "department_id": target_dept_id,
            "assigned_officer": body.assigned_officer,
            "status": "In Progress" if existing["status"] == "Submitted" else existing["status"],
        },
    )
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.display_name,
        action="OFFICER_REASSIGN",
        policy_rule_applied="HUMAN_SUPERVISION",
        decision_summary=f"Assigned to {dept['department_name']} / {body.assigned_officer}. {body.reason}",
    )
    if updated:
        get_event_bus().publish_grievance_event(
            "grievance_updated",
            updated,
            f"{grievance_id} assigned to {dept['department_name']} ({body.assigned_officer}).",
        )
    return updated  # type: ignore[return-value]


@router.patch("/{grievance_id}/category", response_model=GrievanceOut)
def correct_grievance_category(
    grievance_id: str,
    body: CategoryCorrectionRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """An officer fixes the AI's category. Department, SLA and privacy are re-read from the master."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    cat = repo.get_category(body.category_id)
    if not cat:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown category_id")
    if existing["status"] == "Closed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This case is already closed.")
    if cat["category_id"] == existing["category_id"]:
        return existing

    # Privacy only ever tightens: a wrongly labelled sensitive case stays protected.
    hide = bool(existing["identity_hiding"] or cat["identity_hiding"])
    sensitive = bool(existing["sensitive"] or cat["sensitive"])
    created = existing["created_at"]
    if isinstance(created, str):
        created = datetime.fromisoformat(created)
    priority = str(cat["default_priority"])
    if sensitive and priority not in {"HIGH", "CRITICAL"}:
        priority = "HIGH"
    geo = resolve_location_with_privacy(
        taluka=existing["broad_location_taluka"],
        locality=existing["broad_location_locality"],
        geo_lat=existing.get("geo_lat"),
        geo_lng=existing.get("geo_lng"),
        hide_identity=hide,
    )
    updated = repo.update_grievance(
        grievance_id,
        {
            "category_id": cat["category_id"],
            "department_id": cat["responsible_department_id"],
            "assigned_officer": cat["default_assignee"],
            "priority": priority,
            "sla_days": int(cat["sla_days"]),
            "due_at": created + timedelta(days=int(cat["sla_days"])),
            "sensitive": sensitive,
            "identity_hiding": hide,
            "auto_resolution_allowed": bool(cat["auto_resolution_allowed"]) and not sensitive,
            "geo_lat": geo.geo_lat,
            "geo_lng": geo.geo_lng,
            "location_precision": "TALUKA_CENTROID" if hide else existing["location_precision"],
            "status": "In Review",
            "policy_gate_reason": (
                f"OFFICER_CORRECTED_CATEGORY: {existing['category_id']} changed to "
                f"{cat['category_id']}; waiting for an officer to start the work."
            ),
        },
    )
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.display_name,
        action="CATEGORY_CORRECTED",
        policy_rule_applied="OFFICER_OVERRIDE",
        decision_summary=scrub_pii(body.reason),
        # Kept so corrections can later be used as verified training examples.
        metadata={
            "from_category": existing["category_id"],
            "to_category": cat["category_id"],
            "ai_confidence": float(existing["confidence_score"]),
        },
    )
    if updated:
        get_event_bus().publish_grievance_event(
            "grievance_updated", updated, f"{grievance_id} moved to {cat['subcategory']}."
        )
    return updated  # type: ignore[return-value]


@router.patch("/{grievance_id}/status", response_model=GrievanceOut)
def update_grievance_status(
    grievance_id: str,
    body: StatusUpdateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Update ticket status (with optional Before/After Gemini photo check) & notify citizen."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")

    updates: dict = {"status": body.status}
    if body.resolution_text is not None:
        updates["resolution_text"] = body.resolution_text
    if body.status in {"Resolved", "Closed"}:
        updates["resolution_actor"] = "HUMAN_OFFICER"
        updates["ai_auto_closed"] = False
        updates["resolved_at"] = datetime.now(timezone.utc)

    if body.after_image_url and (
        body.after_attachment_id or body.after_image_url != existing.get("after_image_url")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Direct after_image_url values are not accepted; upload via POST /api/media/upload and pass after_attachment_id.",
        )

    claimed_after = (
        _resolve_owned_attachment(repo, body.after_attachment_id, officer, claim=True)
        if body.after_attachment_id
        else None
    )

    try:
        if claimed_after:
            after_bytes = repo.read_attachment_bytes(
                claimed_after["storage_backend"], claimed_after["object_key"]
            )
            if after_bytes is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Uploaded after-repair image bytes could not be retrieved.",
                )
            before_att = repo.get_grievance_media_attachment(grievance_id, "before")
            before_bytes = (
                repo.read_attachment_bytes(before_att["storage_backend"], before_att["object_key"])
                if before_att
                else None
            )
            gemini = GeminiService(cfg)
            updates["after_image_url"] = f"/api/grievances/{grievance_id}/media/after"
            updates["ai_verification_assessment"] = gemini.assess_before_after_repair(
                before_bytes=before_bytes,
                after_bytes=after_bytes,
                complaint_summary=existing["ai_summary"],
            )

        updated = repo.update_grievance(
            grievance_id,
            updates,
            after_attachment_id=claimed_after["attachment_id"] if claimed_after else None,
        )
    except Exception:
        if claimed_after:
            repo.release_media_attachment_claim(claimed_after["attachment_id"])
        raise
    dept = repo.get_department(existing["department_id"])
    vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None

    if vault:
        dispatch_citizen_notification(
            repo,
            cfg,
            grievance_id=grievance_id,
            status=body.status,
            identity_hiding=bool(existing["identity_hiding"]),
            department_name=dept["department_name"] if dept else existing["department_id"],
            phone=vault.get("phone"),
            email=vault.get("email"),
        )

    if dept and updated and body.status == "In Progress" and existing["status"] != "In Progress":
        # The officer has checked a held case, so the department may now start.
        dispatch_department_work_order(
            repo,
            grievance_id=grievance_id,
            department=dept,
            category_id=existing["category_id"],
            priority=existing["priority"],
            taluka=existing["broad_location_taluka"],
            locality=existing["broad_location_locality"],
            policy_gate_reason=existing["policy_gate_reason"],
            sla_alert_status=existing["sla_alert_status"],
            created_by="HUMAN_OFFICER",
            notes=scrub_pii(body.resolution_text) if body.resolution_text else None,
            settings=cfg,
        )

    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.display_name,
        action=f"STATUS_UPDATED_{body.status.upper()}",
        policy_rule_applied="OFFICER_WORKFLOW",
        decision_summary=body.resolution_text or f"Status updated to {body.status}.",
    )
    if updated:
        get_event_bus().publish_grievance_event(
            "grievance_updated",
            updated,
            f"{grievance_id} status updated to {body.status}.",
        )
    return updated  # type: ignore[return-value]


@router.post("/{grievance_id}/dispute", response_model=GrievanceOut)
def confirm_or_dispute_resolution(
    grievance_id: str,
    body: DisputeRequest,
    citizen: AuthenticatedUser = Depends(require_citizen),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Citizen confirms resolution or disputes it (disputes automatically reopen for human review)."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")

    vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None
    require_grievance_owner(citizen, vault)

    if body.action == "confirm":
        if existing["status"] not in {"Resolved", "Auto-Resolved"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only a case marked resolved can be confirmed as fixed.",
            )
        updated = repo.update_grievance(
            grievance_id,
            {"status": "Closed", "resolved_at": datetime.now(timezone.utc)},
        )
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="CITIZEN",
            agent_or_user_name=vault.get("anonymized_alias", "citizen") if vault else "citizen",
            action="CITIZEN_CONFIRMED_RESOLUTION",
            policy_rule_applied="CUSTOMER_CONFIRMATION_GATE",
            decision_summary="Citizen confirmed issue is resolved.",
        )
        if updated:
            get_event_bus().publish_grievance_event(
                "grievance_updated",
                updated,
                f"Citizen confirmed closure for {grievance_id}.",
            )
        return updated  # type: ignore[return-value]

    # Dispute action automatically reopens the ticket for mandatory human review
    dispute_reason = scrub_pii(body.reason or "Issue remains unresolved per citizen feedback.")
    new_count = int(existing.get("dispute_count", 0)) + 1
    updated = repo.update_grievance(
        grievance_id,
        {
            "status": "Disputed",
            "ai_auto_closed": False,
            "resolution_actor": "NOT_RESOLVED",
            "dispute_reason": dispute_reason,
            "dispute_count": new_count,
            "sla_alert_status": "ESCALATED",
        },
    )
    dept = repo.get_department(existing["department_id"])
    if vault:
        dispatch_citizen_notification(
            repo,
            cfg,
            grievance_id=grievance_id,
            status="Disputed (Reopened)",
            identity_hiding=bool(existing["identity_hiding"]),
            department_name=dept["department_name"] if dept else existing["department_id"],
            phone=vault.get("phone"),
            email=vault.get("email"),
        )
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="CITIZEN",
        agent_or_user_name=vault.get("anonymized_alias", "citizen") if vault else "citizen",
        action="CITIZEN_DISPUTED_REOPENED",
        policy_rule_applied="DISPUTE_AUTO_REOPEN",
        decision_summary=f"Ticket reopened automatically after citizen dispute #{new_count}: {dispute_reason}",
    )
    if updated:
        get_event_bus().publish_grievance_event(
            "grievance_disputed",
            updated,
            f"Citizen disputed {grievance_id} (#{new_count}) — reopened & escalated.",
        )
    return updated  # type: ignore[return-value]


@router.post("/{grievance_id}/notify")
def notify_citizen_custom(
    grievance_id: str,
    body: CitizenNotifyRequest,
    request: Request,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Trigger WhatsApp, Twilio SMS, Autonomous Voice Call, or Email outreach."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")

    dept = repo.get_department(existing["department_id"])
    vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None
    base = cfg.public_base_url.strip() or str(request.base_url)
    gather_url = f"{base.rstrip('/')}/api/grievances/{grievance_id}/voice-gather"
    sent = dispatch_custom_outreach(
        repo,
        cfg,
        grievance=existing,
        department_name=dept["department_name"] if dept else existing["department_id"],
        channels=list(body.channels),
        custom_message=body.custom_message,
        phone=vault.get("phone") if vault else None,
        email=vault.get("email") if vault else None,
        gather_action_url=gather_url,
    )
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.display_name,
        action="CITIZEN_OUTREACH_SENT",
        policy_rule_applied="PRIVACY_SAFE_OUTREACH" if existing["identity_hiding"] else "OFFICER_OUTREACH",
        decision_summary=f"Dispatched citizen update via {', '.join(body.channels)}.",
    )
    return {"grievance_id": grievance_id, "dispatched": sent}


async def verify_twilio_request(request: Request, cfg: Settings = Depends(get_settings)) -> None:
    """Only Twilio may press keys on a citizen's behalf. Fails closed outside development."""
    token = cfg.twilio_auth_token.strip()
    if not token:
        if cfg.is_development_env():
            return
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Voice webhook disabled")
    base = (cfg.public_base_url.strip() or str(request.base_url)).rstrip("/")
    query = f"?{request.url.query}" if request.url.query else ""
    form = await request.form()
    expected = twilio_signature(f"{base}{request.url.path}{query}", dict(form), token)
    if not hmac.compare_digest(expected, request.headers.get("X-Twilio-Signature", "")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")


@router.post("/{grievance_id}/voice-gather", dependencies=[Depends(verify_twilio_request)])
def handle_twilio_voice_gather(
    grievance_id: str,
    Digits: str = Form(default=""),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """Interactive Twilio voice-call DTMF webhook (1 = confirm resolved, 2 = reopen/dispute)."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        xml = "<Response><Say language=\"en-IN\">Ticket reference not found. Goodbye.</Say></Response>"
        return Response(content=xml, media_type="application/xml")

    digit = Digits.strip()
    if digit == "1":
        if existing["status"] in {"Resolved", "Auto-Resolved"}:
            updated = repo.update_grievance(
                grievance_id,
                {"status": "Closed", "resolved_at": datetime.now(timezone.utc)},
            )
            record_audit_event(
                repo,
                grievance_id=grievance_id,
                actor="CITIZEN",
                agent_or_user_name="voice-ivr-caller",
                action="CITIZEN_VOICE_CONFIRMED",
                policy_rule_applied="CUSTOMER_CONFIRMATION_GATE",
                decision_summary="Citizen confirmed resolution via autonomous Twilio voice call (pressed 1).",
            )
            if updated:
                get_event_bus().publish_grievance_event(
                    "grievance_updated",
                    updated,
                    f"Citizen confirmed closure for {grievance_id} via Voice IVR.",
                )
            msg = "Thank you. Your grievance has been confirmed closed. Goodbye."
        else:
            msg = "Thank you for confirming. Your ticket remains active with the department team. Goodbye."
        return Response(
            content=f"<Response><Say language=\"en-IN\">{msg}</Say></Response>",
            media_type="application/xml",
        )

    if digit == "2":
        new_count = int(existing.get("dispute_count", 0)) + 1
        updated = repo.update_grievance(
            grievance_id,
            {
                "status": "Disputed",
                "ai_auto_closed": False,
                "resolution_actor": "NOT_RESOLVED",
                "dispute_reason": "Citizen reported unresolved or urgent via automated voice call (pressed 2).",
                "dispute_count": new_count,
                "sla_alert_status": "ESCALATED",
            },
        )
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="CITIZEN",
            agent_or_user_name="voice-ivr-caller",
            action="CITIZEN_VOICE_DISPUTED",
            policy_rule_applied="DISPUTE_AUTO_REOPEN",
            decision_summary="Citizen pressed 2 on automated voice call; ticket reopened and escalated.",
        )
        if updated:
            get_event_bus().publish_grievance_event(
                "grievance_disputed",
                updated,
                f"Citizen disputed {grievance_id} via Voice IVR (pressed 2) — reopened & escalated.",
            )
        return Response(
            content=(
                "<Response><Say language=\"en-IN\">We have reopened and escalated your grievance "
                "for supervising officer review. Thank you.</Say></Response>"
            ),
            media_type="application/xml",
        )

    return Response(
        content="<Response><Say language=\"en-IN\">Thank you for your response. Goodbye.</Say></Response>",
        media_type="application/xml",
    )
