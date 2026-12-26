"""Grievance intake-draft, confirmed LangGraph submission, tracking, and dispute routes."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Response, status

from app.agents.graph import run_grievance_pipeline
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import (
    AssignUpdateRequest,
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
    require_officer,
    scrub_pii,
)
from app.services.audit_service import record_audit_event
from app.services.draft_review import read_preview, review_route, seal_preview
from app.services.routing import assess
from app.services.embedding_service import EmbeddingService
from app.services.event_bus import get_event_bus
from app.services.gemini_service import GeminiService
from app.services.geo_service import resolve_location_with_privacy
from app.services.notification_service import (
    dispatch_citizen_notification,
    dispatch_custom_outreach,
)

router = APIRouter(prefix="/api/grievances", tags=["grievances"])


def _to_auth_uuid(user_id: str) -> str:
    try:
        return str(uuid.UUID(user_id))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nivaran:{user_id}"))


@router.post("/intake-draft", response_model=IntakeDraftResponse)
def create_intake_draft(
    body: IntakeDraftRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> IntakeDraftResponse:
    """Parse text/audio/image into a structured draft requiring citizen confirmation."""
    if not body.complaint_text.strip() and not body.audio_base64 and not body.image_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide complaint text, spoken audio, or a complaint photo.",
        )

    if _user.role != "citizen":
        raise HTTPException(403, "Citizen access required")
    categories = repo.get_categories()
    gemini = GeminiService(cfg)
    shared = dict(complaint_text=body.complaint_text, categories=categories,
                  taluka=body.taluka, locality=body.locality, language=body.language)
    attachment = bool(body.image_url or body.audio_base64)
    if (body.anonymous or assess(body.complaint_text, categories).private or
            (attachment and not (cfg.allow_cloud_media and body.media_consent))):
        analysis = gemini._heuristic_intake(**shared, has_audio=bool(body.audio_base64),
                                            has_image=bool(body.image_url))
    else:
        img = repo.download_attachment_bytes(body.image_url)
        analysis = gemini.analyze_intake(**shared, audio_base64=body.audio_base64,
                                         audio_mime_type=body.audio_mime_type, image_bytes=img,
                                         image_mime_type="image/webp" if img and img[8:12] == b"WEBP" else None)
    raw = scrub_pii(str(analysis.get("transcript_text") or body.complaint_text)).strip()
    english = scrub_pii(str(analysis.get("english_complaint_text") or raw)).strip()
    try:
        score = float(analysis.get("confidence_score", 0))
        if not math.isfinite(score) or not 0 <= score <= 1:
            score = 0
    except (TypeError, ValueError):
        score = 0
    review = review_route(
        repo, categories, original=body.complaint_text, raw=raw, english=english,
        hint=str(analysis.get("suggested_category_id") or ""), taluka=body.taluka,
        anonymous=body.anonymous, attachment=attachment, model_score=score,
    )
    cat = review.category or {}
    geo = resolve_location_with_privacy(
        taluka=body.taluka, locality=body.locality, geo_lat=body.geo_lat,
        geo_lng=body.geo_lng, hide_identity=review.hidden,
    )
    missing = analysis.get("missing_details")
    details = [s for s in missing if isinstance(s, str)] if isinstance(missing, list) else []
    if review.hold == "VERIFY_LOCATION":
        details.append("Confirm the incident taluka in Nanded district.")
    elif review.hold and not details:
        details.append("Please check the service and wording with an officer.")
    return IntakeDraftResponse(
        draft_token=seal_preview(review, _user.user_id, cfg.jwt_secret, raw, english),
        answer_preview=review.answer, emergency_help=review.urgent,
        needs_clarification=bool(review.hold),
        suggested_department_id=(review.department or {}).get("department_id"),
        detected_language=str(analysis.get("detected_language") or body.language),
        transcript_text=raw, english_complaint_text=english,
        suggested_category_id=cat.get("category_id", ""),
        suggested_category=cat.get("category", ""),
        suggested_subcategory=cat.get("subcategory", ""),
        broad_location_taluka=geo.taluka, broad_location_locality=geo.locality,
        geo_lat=geo.geo_lat, geo_lng=geo.geo_lng,
        urgency="CRITICAL" if review.urgent else cat.get("default_priority", "MEDIUM"),
        sentiment=str(analysis.get("sentiment") or "Concerned"),
        confidence_score=review.score, missing_details=details,
        ai_summary=str(analysis.get("ai_summary") or cat.get("subcategory") or "Verify service"),
        ai_image_assessment=analysis.get("ai_image_assessment") if isinstance(
            analysis.get("ai_image_assessment"), str) else None,
        requires_human_review_preview=bool(
            review.hidden or not cat.get("auto_resolution_allowed")
            or review.score < cfg.auto_resolve_confidence_threshold
            or cat.get("default_priority") == "CRITICAL"
        ),
        identity_hiding_preview=review.hidden,
    )


@router.post("", response_model=GrievanceOut, status_code=status.HTTP_201_CREATED)
def submit_confirmed_grievance(
    body: GrievanceSubmitRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Confirm citizen draft, isolate PII in citizen_vault, and run LangGraph pipeline."""
    if user.role != "citizen":
        raise HTTPException(403, "Citizen access required")
    if not body.raw_complaint_text.strip() or not body.english_complaint_text.strip():
        raise HTTPException(422, "Confirm a nonempty complaint")
    if not body.confirmed_by_citizen:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Citizen confirmation gate required before creating a ticket.",
        )

    cat = repo.get_category(body.category_id)
    if not cat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown category_id: {body.category_id}",
        )

    previous = read_preview(body.draft_token, user.user_id, cfg.jwt_secret)
    review = review_route(
        repo, repo.get_categories(), raw=body.raw_complaint_text, english=body.english_complaint_text,
        hint=body.category_id, taluka=body.broad_location_taluka, anonymous=body.anonymous,
        previous=previous, attachment=bool(body.image_url or body.audio_base64),
    )
    if not review.category:
        raise HTTPException(409, "Confirm the service before filing.")
    alias = generate_anon_alias()
    effective_hide = review.hidden
    vault_id = repo.create_citizen_vault(
        auth_user_id=_to_auth_uuid(user.user_id),
        anonymized_alias=alias,
        full_name=None if body.anonymous else (body.citizen_name or user.display_name),
        phone=None if body.anonymous else (body.citizen_phone or user.phone),
        email=None if body.anonymous else body.citizen_email,
        precise_address=None if effective_hide else body.precise_address,
        precise_lat=None if effective_hide else body.geo_lat,
        precise_lng=None if effective_hide else body.geo_lng,
    )

    known_names = [n for n in [body.citizen_name, user.display_name] if n]
    known_phones = [p for p in [body.citizen_phone, user.phone] if p]
    known_emails = [e for e in [body.citizen_email] if e]

    scrubbed_raw = scrub_pii(
        body.raw_complaint_text,
        known_names=known_names,
        known_phones=known_phones,
        known_emails=known_emails,
    )
    scrubbed_en = scrub_pii(
        body.english_complaint_text,
        known_names=known_names,
        known_phones=known_phones,
        known_emails=known_emails,
    )

    grievance_id = repo.next_grievance_id()
    gemini = GeminiService(cfg)
    embedder = EmbeddingService(cfg)

    final_state = run_grievance_pipeline(
        repo=repo,
        settings=cfg,
        gemini=gemini,
        embedder=embedder,
        initial_state={
            "grievance_id": grievance_id,
            "vault_id": vault_id,
            "anonymized_alias": alias,
            "citizen_phone": None if body.anonymous else (body.citizen_phone or user.phone),
            "citizen_email": None if body.anonymous else body.citizen_email,
            "anonymous": effective_hide,
            "original_language": body.original_language,
            "raw_complaint_text": scrubbed_raw,
            "english_complaint_text": scrubbed_en,
            "category_id": review.category["category_id"],
            "private_review": review.hidden,
            "immediate_danger": review.urgent,
            "routing_hold": review.hold,
            "approved_answer": review.answer if previous and body.answer_acknowledged else None,
            "broad_location_taluka": body.broad_location_taluka,
            "broad_location_locality": body.broad_location_locality,
            "geo_lat": body.geo_lat,
            "geo_lng": body.geo_lng,
            "image_url": body.image_url,
            "ai_image_assessment": body.ai_image_assessment,
            "sentiment": body.sentiment,
            "confidence_score": review.score,
        },
    )
    persisted = final_state["persisted_grievance"]
    get_event_bus().publish_grievance_event(
        "grievance_created",
        persisted,
        f"New citizen grievance {persisted['grievance_id']} ({persisted['broad_location_taluka']}) logged.",
    )
    return persisted


@router.get("/my", response_model=list[GrievanceOut])
def list_my_grievances(
    user: AuthenticatedUser = Depends(get_current_user),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Return tickets submitted by the authenticated citizen."""
    return repo.list_grievances_by_auth_user(_to_auth_uuid(user.user_id))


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
    if user.role == "citizen":
        if not vault or str(vault.get("auth_user_id")) != _to_auth_uuid(user.user_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")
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

    if body.status == "Closed" or existing["status"] == "Closed":
        raise HTTPException(409, "Only the citizen can confirm closure")
    if body.status == "Resolved" and not (body.resolution_text or "").strip():
        raise HTTPException(409, "Provide a resolution note describing the completed work")
    updates: dict = {"status": body.status}
    if body.resolution_text is not None:
        updates["resolution_text"] = body.resolution_text
    if body.status == "Resolved":
        updates["resolution_actor"] = "HUMAN_OFFICER"
        updates["ai_auto_closed"] = False
        updates["resolved_at"] = datetime.now(timezone.utc)

    if body.after_image_url:
        updates["after_image_url"] = body.after_image_url
    if body.after_image_url and cfg.allow_cloud_media and not existing["identity_hiding"]:
        after_bytes = repo.download_attachment_bytes(body.after_image_url)
        before_bytes = repo.download_attachment_bytes(existing.get("image_url"))
        if after_bytes:
            gemini = GeminiService(cfg)
            updates["ai_verification_assessment"] = gemini.assess_before_after_repair(
                before_bytes=before_bytes,
                after_bytes=after_bytes,
                complaint_summary=existing["ai_summary"],
            )

    updated = repo.update_grievance(grievance_id, updates)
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
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Citizen confirms resolution or disputes it (disputes automatically reopen for human review)."""
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")

    vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None
    if user.role != "citizen" or not vault or str(vault.get("auth_user_id")) != _to_auth_uuid(user.user_id):
        raise HTTPException(403, "Only the filing citizen may respond.")
    if body.action == "confirm":
        if existing["status"] not in {"Resolved", "Auto-Resolved"}:
            raise HTTPException(409, "The issue has no resolution to confirm.")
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
            "resolved_at": None,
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
    # Voice notifications are one-way until provider and caller verification exist.
    sent = dispatch_custom_outreach(
        repo,
        cfg,
        grievance=existing,
        department_name=dept["department_name"] if dept else existing["department_id"],
        channels=list(body.channels),
        custom_message=body.custom_message,
        phone=vault.get("phone") if vault else None,
        email=vault.get("email") if vault else None,
        gather_action_url=None,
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


@router.post("/{grievance_id}/voice-gather")
def handle_twilio_voice_gather(
    grievance_id: str,
    Digits: str = Form(default=""),
    user: AuthenticatedUser = Depends(get_current_user),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> Response:
    """Require an authenticated owner. An unsigned provider callback cannot change state."""
    digit = Digits.strip()
    if digit not in {"1", "2"}:
        raise HTTPException(422, "Choose 1 or 2")
    body = DisputeRequest(action="confirm" if digit == "1" else "dispute")
    confirm_or_dispute_resolution(grievance_id, body, user, cfg, repo)
    msg = "Closure confirmed." if digit == "1" else "Your grievance has been reopened for review."
    return Response(content=f'<Response><Say language="en-IN">{msg}</Say></Response>',
                    media_type="application/xml")
