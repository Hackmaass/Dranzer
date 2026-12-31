"""Grievance intake-draft, confirmed LangGraph submission, tracking, and dispute routes."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import hashlib
from datetime import datetime, timedelta
import hmac
import logging
from typing import Any, Literal
import uuid

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, Request, Response, status

from app.agents import case_officer
from app.agents.graph import run_grievance_pipeline
from app.agents.nodes.action_explain import write_explanation
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions import clock, hooks, join, policy, policy_link, security, tasks
from app.extensions.escalation import for_citizen
from app.schemas import (
    AssignUpdateRequest,
    BeforePhoto,
    CategoryCorrectionRequest,
    CitizenNotifyRequest,
    DisputeRequest,
    GrievanceOut,
    GrievanceSubmitRequest,
    IntakeDraftRequest,
    IntakeDraftResponse,
    OfficerCaseOut,
    StatusUpdateRequest,
)
from app.security import (
    AuthenticatedUser,
    clean_place,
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
from app.services import ai_log
from app.services.ai_client import start, time_budget
from app.services.access import officer_case, require_may, require_mover
from app.services.audit_service import record_audit_event, record_audit_events
from app.services.embedding_service import EmbeddingService
from app.services.event_bus import get_event_bus
from app.services.gemini_service import PHOTO_NOT_SEEN, REPAIR_NOT_SEEN, GeminiService
from app.services.case_lifecycle import (
    FIXED_STATUSES,
    NO_REASON,
    SAME_PERSON,
    LifecycleError,
    after_officer_change,
    check_officer_change,
    appeal_words,
    closed_it_before,
    confirm_fixed,
    reopen_for_citizen,
)
from app.services.field_work import NOBODY
from app.services.follow_up import NOT_HEARD, follow_up_question, heard_nothing
from app.services.holds import INTEGRITY_HOLD, released_reason, waits_for_supervisor
from app.services.geo_service import (
    PLACE_NOT_TOLD,
    find_taluka,
    local_coordinates,
    resolve_location_with_privacy,
)
from app.services.idempotency import IdempotencyStore
from app.services.media_service import ALLOWED_IMAGE_TYPES, decode_audio_payload
from app.services.office_view import for_office
from app.services.photo_proof import TAKE_A_NEW_ONE, note_old_photo, seen_before
from app.services.priority_service import explain_priority
from app.services.routing_service import (
    NO_MATCH,
    AuthorizedRoute,
    draft_claims,
    matches_preview,
    UNSURE,
    alleges_corruption,
    authorize_route,
    fallback_category_id,
    gives_ai_orders,
    screen_safety,
    sign_draft,
    signed_image_assessment,
    signed_reading,
)
from app.services.information_service import official_answer
from app.services.notification_service import (
    dispatch_citizen_notification,
    dispatch_custom_outreach,
)

from app.services.sarvam_service import transcribe
from app.services.sorting_service import Danger, Reading, check_danger, read_words

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/grievances", tags=["grievances"])


CHANGED = "Someone else has just changed this case. Please open it again."
_GENERIC_NAMES = {"Anonymous Citizen", "Verified Citizen", "Citizen"}


def as_read(case: dict[str, Any]) -> dict[str, Any]:
    """Save only if nobody changed these since the officer's request read the case."""
    return {key: case[key] for key in ("status", "department_id", "category_id")}


def _own_name(user: AuthenticatedUser) -> str | None:
    return None if user.display_name in _GENERIC_NAMES else user.display_name


def resolve_owned_attachment(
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
        attachment = resolve_owned_attachment(repo, body.attachment_id, user, claim=False)
        if body.describe_photo:
            img_bytes = repo.read_attachment_bytes(
                attachment["storage_backend"], attachment["object_key"]
            )
        if body.describe_photo and img_bytes is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment content could not be retrieved.",
            )
        img_mime = str(attachment["content_type"]) if img_bytes else None

    answer = (body.follow_up_answer or "").strip()
    # Sarvam listens first. If it cannot, the recording goes to Gemini with the rest of the draft.
    audio_base64 = body.audio_base64
    clip = decode_audio_payload(audio_base64, body.audio_mime_type)
    heard = transcribe(cfg, *clip, body.language, seconds=body.audio_seconds) if clip else None
    if heard and heard_nothing(heard.text):
        heard = None  # Probably silence. Gemini listens again, or the citizen is asked to say it again.
    if heard:
        audio_base64 = None
    spoken = heard.text if heard else ""
    complaint_text = "\n".join(part for part in (spoken, body.complaint_text.strip(), answer) if part)
    known_names = [name for name in [_own_name(user)] if name]
    known_phones = [p for p in (user.phone, user.contact_phone) if p]
    locality = clean_place(body.locality, known_names=known_names)

    def cleaned(text: Any) -> str:
        return scrub_pii(str(text), known_names=known_names, known_phones=known_phones)

    # Typed words, or speech that Sarvam wrote down. They stay as they are; no model rewrites them.
    own_words = "" if audio_base64 else cleaned(complaint_text)
    translating = start(
        lambda: gemini.analyze_intake(
            complaint_text=cleaned(complaint_text),
            categories=categories,
            taluka=body.taluka,
            locality=locality,
            language=heard.language if heard and heard.language and body.language == "auto" else body.language,
            audio_base64=audio_base64,
            audio_mime_type=body.audio_mime_type,
            image_bytes=img_bytes,
            image_mime_type=img_mime,
        )
    )
    reading = read_words(cfg, own_words, categories) if own_words else Reading()
    analysis = translating.result()
    transcript = own_words or cleaned(analysis.get("transcript_text") or complaint_text)
    silent = bool(body.audio_base64 and not complaint_text.strip() and transcript != NOT_HEARD and heard_nothing(transcript))
    if silent:
        transcript = NOT_HEARD
    elif not own_words and transcript and transcript != NOT_HEARD:
        reading = read_words(cfg, transcript, categories)
    english = transcript if silent else cleaned(analysis.get("english_complaint_text") or transcript)
    # The sorter read the words. Only a photo can say more than an unclear sentence.
    sorted_from_words = reading.category_id is not None and (reading.clear or not img_bytes)
    category_id, conf_score = (
        (reading.category_id, reading.confidence)
        if sorted_from_words
        else (str(analysis.get("suggested_category_id")), float(analysis.get("confidence_score", 0.0)))
    )
    if silent:
        category_id, conf_score = fallback_category_id(categories), NO_MATCH
    if reading.joke or gives_ai_orders(f"{complaint_text}\n{transcript}"):
        conf_score = min(conf_score, UNSURE)
    cat = repo.get_category(str(category_id)) or repo.get_category(fallback_category_id(categories))
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Category Master is not loaded."
        )
    if not (cat["sensitive"] or cat["identity_hiding"]):
        safety = screen_safety(f"{complaint_text}\n{transcript}\n{english}", categories)
        protected_id = safety.category_id if safety else reading.danger.category_id
        if protected_id:
            cat = repo.get_category(protected_id) or cat
    hide_identity = bool(
        cat["sensitive"]
        or cat["identity_hiding"]
        or body.anonymous
        or user.is_anonymous
        or user.auth_type == "anonymous"
    )
    geo = resolve_location_with_privacy(
        taluka=body.taluka,
        locality=locality,
        geo_lat=body.geo_lat,
        geo_lng=body.geo_lng,
        hide_identity=hide_identity,
    )

    cat = policy_link.for_place(repo, cat, geo.taluka)  # What the citizen is told is what filing will do.

    missing = list(analysis.get("missing_details") or [])
    if not geo.taluka and "Taluka" not in missing:
        missing.append("Taluka")

    english_text = english
    summary_text = cleaned(analysis.get("ai_summary") or cat["subcategory"])
    image_assessment = analysis.get("ai_image_assessment")

    detected_language = str(analysis.get("detected_language") or "en")
    question = follow_up_question(
        category=cat,
        categories=categories,
        confidence=conf_score,
        threshold=cfg.auto_resolve_confidence_threshold,
        transcript=transcript,
        language=detected_language if body.language == "auto" else body.language,
        already_asked=body.follow_up_answer is not None,
    )
    unheard = transcript == NOT_HEARD
    preview = None if hide_identity or unheard else official_answer(
        raw_text=transcript,
        english_text=english_text,
        category=cat,
        categories=categories,
        departments=repo.get_departments(),
        language=detected_language if body.language == "auto" else body.language,
        has_photo=bool(body.attachment_id),
    )
    return IntakeDraftResponse(
        detected_language=detected_language,
        needs_clarification=unheard or bool(question and not preview),
        transcript_text="" if unheard else transcript,
        english_complaint_text=english_text,
        suggested_category_id="" if unheard else cat["category_id"],
        suggested_category=cat["category"],
        suggested_subcategory=cat["subcategory"],
        broad_location_taluka=geo.taluka,
        broad_location_locality=geo.locality,
        geo_lat=geo.geo_lat,
        geo_lng=geo.geo_lng,
        urgency=str(analysis.get("urgency") or cat["default_priority"]),  # type: ignore[arg-type]
        sentiment=str(analysis.get("sentiment") or "Concerned"),
        confidence_score=conf_score,
        missing_details=missing,
        ai_summary=summary_text,
        ai_image_assessment=image_assessment,
        requires_human_review_preview=bool(
            cat["sensitive"]
            or cat["identity_hiding"]
            or not cat["auto_resolution_allowed"]
            or cat.get("local_review")
            or conf_score < cfg.auto_resolve_confidence_threshold
            or reading.danger
            or alleges_corruption(f"{transcript}\n{english}")
        ),
        identity_hiding_preview=hide_identity,
        follow_up_question=None if preview else question,
        answer_preview=preview,
        draft_token=None if unheard else sign_draft(
            private=hide_identity,
            preview=preview,
            user_id=user.user_id,
            raw_text=transcript,
            english_text=english_text,
            category_id=cat["category_id"],
            confidence=conf_score,
            secret=cfg.jwt_secret,
            image_assessment=image_assessment,
            attachment_id=body.attachment_id,
            own_words=sorted_from_words,
            joke=reading.joke,
            by="sarvam-prism" if sorted_from_words else str(analysis.get("by") or cfg.gemini_model),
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
    body.geo_lat, body.geo_lng = local_coordinates(body.geo_lat, body.geo_lng)
    if not idempotency_key:
        return create_grievance(body, user, cfg, repo)
    created: list[dict] = []

    def create() -> str:
        earlier = repo.find_submission(user.user_id, idempotency_key)  # Survives a server restart.
        if earlier:
            return earlier
        created.append(create_grievance(body, user, cfg, repo, submission_key=(user.user_id, idempotency_key)))
        return str(created[0]["grievance_id"])

    store: IdempotencyStore = request.app.state.submit_idempotency
    grievance_id, _ = store.run(user.user_id, idempotency_key, create)
    if created:
        return created[0]
    existing = repo.get_grievance(grievance_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grievance not found")
    return existing


def create_grievance(*args: Any, **kwargs: Any) -> dict:
    """The one way to file a complaint, for the older form and for the chat. Arguments: see ``_file_grievance``."""
    cfg: Settings = args[2]
    with time_budget(cfg.ai_submission_seconds):
        return _file_grievance(*args, **kwargs)


def _file_grievance(
    body: GrievanceSubmitRequest,
    user: AuthenticatedUser,
    cfg: Settings,
    repo: DatabaseRepository,
    submission_key: tuple[str, str] | None = None,
    *,
    place_known: bool = True,
    since: str = "",
    known_danger: Danger | None = None,
    asked: list[dict[str, str]] | None = None,
    embedding: list[float] | None = None,
    explain_later: Callable[[Callable[[], None]], object] | None = None,
    answered: str | None = None,
    ai_steps: list[dict[str, Any]] | None = None,
) -> dict:
    """Confirm citizen draft, isolate PII in citizen_vault, and run LangGraph pipeline.

    ``place_known=False``: the person was asked and could not name the place, so an officer has to find out.
    ``since``: since when, in the person's own words.
    ``known_danger``: found earlier in the conversation. It counts even if the check finds nothing this time.
    ``asked``: the question the AI chose, with the answer. "Only one" means nothing to an officer without it.
    ``embedding``: the search numbers of exactly this English text, prepared earlier. Empty: they did not come in time,
    so go on without them.
    ``explain_later``: takes the work that the citizen need not wait for: the officer's text and missing search numbers.
    ``answered``: a question, with the answer that the chat built from the official list and the citizen wants to keep.
    It counts only if the danger check finds nothing here either.
    ``ai_steps``: what the AI did in the conversation, as lines for the log (see ``ai_log``).
    """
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

    known_names = [n for n in [body.citizen_name, _own_name(user)] if n]
    known_phones = [p for p in [None if user.is_anonymous else user.phone, user.contact_phone, body.citizen_phone] if p]
    known_emails = [e for e in [body.citizen_email] if e]
    locality = clean_place(body.broad_location_locality, known_names=known_names)

    # The app's category and confidence are hints; the server decides what the policy gate sees.
    categories = repo.get_categories()
    english_text = body.english_complaint_text
    words = scrub_pii(
        body.raw_complaint_text, known_names=known_names, known_phones=known_phones, known_emails=known_emails
    )
    claims = draft_claims(body.draft_token, cfg.jwt_secret)
    if claims and claims.get("sub") != user.user_id:
        if body.answer_acknowledged:
            raise HTTPException(403, "Draft does not belong to this user.")
        claims = {}
    signed = signed_reading(
        body.draft_token,
        user_id=user.user_id,
        raw_text=body.raw_complaint_text,
        english_text=english_text,
        category_id=cat["category_id"],
        secret=cfg.jwt_secret,
    )
    gemini = GeminiService(cfg)
    if signed:
        verified, own_words, joke = signed.confidence, signed.own_words, signed.joke
        danger, sorted_by = check_danger(cfg, words, categories), signed.by or ("sarvam-prism" if own_words else cfg.gemini_model)
    else:
        # Edited text, a changed category, or an older app: read the final text again on the server.
        fresh_job = (
            start(
                lambda: gemini.analyze_intake(
                    complaint_text=words, categories=categories, taluka=body.broad_location_taluka, locality=locality
                )
            )
            if cfg.has_gemini and not answered
            else None
        )
        reading = read_words(cfg, words, categories)
        verified, own_words, joke, danger = None, reading.category_id is not None, reading.joke, reading.danger
        sorted_by = "sarvam-prism" if own_words else ai_log.RULES
        if reading.category_id == cat["category_id"]:
            verified = min(reading.confidence, UNSURE) if joke else reading.confidence
        if fresh_job:
            fresh = fresh_job.result()
            english_text = str(fresh.get("english_complaint_text") or english_text)
            if not own_words and fresh["suggested_category_id"] == cat["category_id"]:
                verified, sorted_by = float(fresh["confidence_score"]), str(fresh.get("by") or cfg.gemini_model)
    danger = danger or known_danger or danger
    if not place_known:
        locality = PLACE_NOT_TOLD
        verified = None if verified is None else min(verified, UNSURE)
    taluka = find_taluka(body.broad_location_taluka, body.geo_lat, body.geo_lng)
    if not taluka or len(locality) < 2:
        raise HTTPException(
            status_code=422,
            detail="Tell us where the problem is: a taluka in this district and a village, area or landmark.",
        )
    route = authorize_route(
        raw_text=body.raw_complaint_text,
        english_text=f"{body.english_complaint_text}\n{english_text}",
        category=cat,
        categories=categories,
        verified_confidence=verified,
        own_words=own_words,
        danger_category_id=danger.category_id,
    )
    if route.missing_service:
        raise HTTPException(503, "No protected service is available for this complaint.")
    prior_private = bool(claims.get("private"))
    if prior_private and not signed and not route.hold_reason:
        route = AuthorizedRoute(route.category_id, UNSURE, "SAFETY_SCREEN_HOLD: Edited private draft needs review.")
    cat = policy_link.for_place(repo, repo.get_category(route.category_id) or cat, taluka)
    if danger or route.hold_reason or cat["sensitive"] or not cat["auto_resolution_allowed"]:
        answered = None  # A person looks at it.
    if cat["sensitive"] or cat["identity_hiding"] or route.hold_reason:
        locality = clean_place(locality, private=True) or f"{taluka} Town"
    if not repo.get_department(cat["responsible_department_id"]):
        logger.error("Category %s has no valid department in the directory", cat["category_id"])
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No department is set up for this problem yet. Your complaint was not sent. Please try again later.",
        )

    # Only a matching signed preview can authorize a form answer. Chat supplies its own confirmed answer.
    if signed and body.answer_acknowledged and not (prior_private or danger or route.hold_reason or body.anonymous):
        candidate = official_answer(
            raw_text=body.raw_complaint_text,
            english_text=english_text,
            category=cat,
            categories=categories,
            departments=repo.get_departments(),
            language=body.original_language,
            has_photo=bool(body.attachment_id),
        )
        if candidate and matches_preview(claims, candidate):
            answered = candidate

    claimed_attachment = (
        resolve_owned_attachment(repo, body.attachment_id, user, claim=True)
        if body.attachment_id
        else None
    )

    try:
        alias = generate_anon_alias()
        hide_pii = bool(
            prior_private
            or route.protected
            or cat["identity_hiding"]
            or body.anonymous
            or user.is_anonymous
            or user.auth_type == "anonymous"
        )
        effective_hide = hide_pii
        # Authoritative verified phone comes solely from the server-verified JWT claim, never client payload.
        verified_phone = None if hide_pii else user.phone
        vault_id = str(uuid.uuid4())
        vault_payload = {
            "vault_id": vault_id,
            "auth_user_id": to_auth_uuid(user.user_id),
            "anonymized_alias": alias,
            "full_name": None if hide_pii else (body.citizen_name or _own_name(user)),
            "phone": verified_phone,
            "contact_phone": None if hide_pii else user.contact_phone,
            "email": None if hide_pii else body.citizen_email,
            "precise_address": None if hide_pii else body.precise_address,
            "precise_lat": None if hide_pii else body.geo_lat,
            "precise_lng": None if hide_pii else body.geo_lng,
        }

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
        photo_seen = signed_image_assessment(
            body.draft_token,
            body.ai_image_assessment,
            user_id=user.user_id,
            attachment_id=body.attachment_id,
            secret=cfg.jwt_secret,
        )
        steps = list(ai_steps or [])
        if photo_seen and photo_seen != PHOTO_NOT_SEEN and not any(step["action"] == "PHOTO_DESCRIBED" for step in steps):
            steps.append(ai_log.photo_described(cfg.gemini_model, agreed=False))
        moved = cat["category_id"] != body.category_id  # The danger check knew better than the sorter.
        steps += [
            ai_log.danger_checked(danger, has_model=cfg.has_sarvam),
            ai_log.type_suggested(
                cat, model=(danger.found_by or ai_log.RULES) if moved else sorted_by, sure=route.confidence, joke=joke
            ),
        ]

        final_state = run_grievance_pipeline(
            repo=repo,
            settings=cfg,
            gemini=gemini,
            embedder=embedder,
            initial_state={
                "grievance_id": grievance_id,
                "vault_id": vault_id,
                "vault_payload": vault_payload,
                "submission_key": submission_key,
                "attachment_id": claimed_attachment["attachment_id"] if claimed_attachment else None,
                "anonymized_alias": alias,
                "citizen_phone": verified_phone,
                "citizen_email": None if hide_pii else body.citizen_email,
                "anonymous": effective_hide,
                "original_language": body.original_language,
                "raw_complaint_text": scrubbed_raw,
                "english_complaint_text": scrubbed_en,
                "category_id": cat["category_id"],
                "broad_location_taluka": taluka,
                "broad_location_locality": locality,
                "geo_lat": body.geo_lat,
                "geo_lng": body.geo_lng,
                "image_url": grievance_media_url,
                "ai_image_assessment": photo_seen,
                "audio_base64": body.audio_base64,
                "audio_mime_type": body.audio_mime_type,
                "sentiment": body.sentiment,
                "confidence_score": route.confidence,
                "safety_hold_reason": route.hold_reason,
                "urgent": "now" in danger.kinds,
                "sorted_by": sorted_by,
                "embedding": embedding,
                "explain_later": explain_later is not None,
                "ai_steps": steps,
                "case_notes": {
                    "sorted_by": sorted_by,
                    **({"since": since} if since else {}),
                    **({"danger": list(danger.kinds)} if danger else {}),
                    **({} if place_known else {"missing": ["place"]}),
                    **({"asked": asked} if asked else {}),
                    # Only a hint for the officer. The AI never rejects or closes a complaint.
                    **({"suggestion": "NOT_A_COMPLAINT"} if joke and not (danger or route.hold_reason) else {}),
                },
                "official_answer": answered,
            },
        )
    except Exception:
        if claimed_attachment:
            repo.release_media_attachment_claim(claimed_attachment["attachment_id"])
        raise

    persisted = final_state["persisted_grievance"]
    # The case is saved, so officers see it now. The extensions add to it a moment later.
    get_event_bus().publish_grievance_event(
        "grievance_created",
        persisted,
        f"New citizen grievance {persisted['grievance_id']} ({persisted['broad_location_taluka']}) logged.",
    )
    policy.keep_answers(repo, persisted, body.details)
    hooks.fire("case_filed", repo, cfg, persisted)
    if explain_later:
        explain_later(lambda: _after_filing(repo, cfg, final_state))
    else:
        case_officer.wake(repo, cfg, persisted["grievance_id"], case_officer.FILED)
    return persisted


def _after_filing(repo: DatabaseRepository, cfg: Settings, state: dict[str, Any]) -> None:
    try:
        write_explanation(repo, cfg, state)
    finally:  # One after the other: both write into the notes of the case.
        case_officer.wake(repo, cfg, state["grievance_id"], case_officer.FILED)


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
    require_grievance_reader(user, vault, grievance, photo=True)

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
    return [for_citizen(repo, row) for row in repo.list_grievances_by_auth_user(to_auth_uuid(citizen.user_id))]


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
    require_grievance_reader(user, vault, row)
    row["anonymized_alias"] = vault.get("anonymized_alias") if vault else None
    return for_citizen(repo, row) if user.role == "citizen" else row


@router.patch("/{grievance_id}/assign", response_model=OfficerCaseOut)
def assign_grievance(
    grievance_id: str,
    body: AssignUpdateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Reassign department or duty officer and record HUMAN_OFFICER audit trail."""
    existing = officer_case(repo, grievance_id, officer)
    require_may(officer, "move")

    target_dept_id = body.department_id or existing["department_id"]
    dept = repo.get_department(target_dept_id)
    if not dept:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department_id")

    require_mover(officer, existing, target_dept_id)

    with repo.transaction():
        updated = repo.update_grievance(
            grievance_id,
            {
                "department_id": target_dept_id,
                "assigned_officer": body.assigned_officer,
                "status": "In Progress" if existing["status"] == "Submitted" else existing["status"],
                **({"policy_gate_reason": released_reason(existing)} if waits_for_supervisor(existing) else {}),
                **({} if target_dept_id == existing["department_id"] else NOBODY),
            },
            only_if=as_read(existing),
        )
        if not updated:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="HUMAN_OFFICER",
            agent_or_user_name=officer.signature,
            action="OFFICER_REASSIGN",
            policy_rule_applied="HUMAN_SUPERVISION",
            decision_summary=f"Assigned to {dept['department_name']} / {body.assigned_officer}. {scrub_pii(body.reason)}",
        )
    if updated:
        get_event_bus().publish_grievance_event(
            "grievance_updated",
            updated,
            f"{grievance_id} assigned to {dept['department_name']} ({body.assigned_officer}).",
        )
    return for_office(repo, [updated], officer.scope)[0]


@router.patch("/{grievance_id}/category", response_model=OfficerCaseOut)
def correct_grievance_category(
    grievance_id: str,
    body: CategoryCorrectionRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """An officer fixes the AI's category. Department, SLA and privacy are re-read from the master."""
    existing = officer_case(repo, grievance_id, officer)
    require_may(officer, "sort")
    cat = repo.get_category(body.category_id)
    if not cat:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown category_id")
    cat = policy_link.for_place(repo, cat, existing["broad_location_taluka"])
    if existing["status"] == "Closed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This case is already closed.")
    if cat["category_id"] == existing["category_id"]:
        return for_office(repo, [existing], officer.scope)[0]

    if not repo.get_department(cat["responsible_department_id"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="That category has no department in the directory."
        )

    require_mover(officer, existing, cat["responsible_department_id"])

    # Privacy only ever tightens: a wrongly labelled sensitive case stays protected.
    hide = bool(existing["identity_hiding"] or cat["identity_hiding"])
    sensitive = bool(existing["sensitive"] or cat["sensitive"])
    created = existing["created_at"]
    if isinstance(created, str):
        created = datetime.fromisoformat(created)
    explained = explain_priority(
        category=cat,
        text=f"{existing['raw_complaint_text']}\n{existing['english_complaint_text']}",
        safety_hold=sensitive,
    )
    geo = resolve_location_with_privacy(
        taluka=existing["broad_location_taluka"],
        locality=existing["broad_location_locality"],
        geo_lat=existing.get("geo_lat"),
        geo_lng=existing.get("geo_lng"),
        hide_identity=hide,
    )
    with repo.transaction():
        updated = repo.update_grievance(
            grievance_id,
            {
                "category_id": cat["category_id"],
                "department_id": cat["responsible_department_id"],
                "assigned_officer": cat["default_assignee"],
                "priority": explained["level"],
                "sla_days": int(cat["sla_days"]),
                "due_at": created + timedelta(days=int(cat["sla_days"])),
                "sensitive": sensitive,
                "identity_hiding": hide,
                "auto_resolution_allowed": bool(cat["auto_resolution_allowed"]) and not sensitive,
                "geo_lat": geo.geo_lat,
                "geo_lng": geo.geo_lng,
                "location_precision": "TALUKA_CENTROID" if hide else existing["location_precision"],
                # A private case never stays in a group that other officers review.
                "duplicate_group_id": None if sensitive else existing.get("duplicate_group_id"),
                **NOBODY,
                "status": "In Review",
                "policy_gate_reason": (
                    f"OFFICER_CORRECTED_CATEGORY: {existing['category_id']} changed to "
                    f"{cat['category_id']}; waiting for an officer to start the work."
                    + (f" {INTEGRITY_HOLD}: The supervisor has not released it yet." if waits_for_supervisor(existing) else "")
                ),
            },
            only_if=as_read(existing),
        )
        if not updated:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
        record_audit_event(
            repo,
            grievance_id=grievance_id,
            actor="HUMAN_OFFICER",
            agent_or_user_name=officer.signature,
            action="CATEGORY_CORRECTED",
            policy_rule_applied="OFFICER_OVERRIDE",
            decision_summary=scrub_pii(body.reason),
            # Kept so corrections can later be used as verified training examples.
            metadata={
                "from_category": existing["category_id"],
                "to_category": cat["category_id"],
                "ai_confidence": float(existing["confidence_score"]),
                "priority": explained,
            },
        )
    if updated:
        policy.look_again(repo, updated)  # Another type can ask for other details.
        get_event_bus().publish_grievance_event(
            "grievance_updated", updated, f"{grievance_id} moved to {cat['subcategory']}."
        )
    return for_office(repo, [updated], officer.scope)[0]


# What each new status asks of the officer's role. Every other one is sorting.
_STATUS_NEEDS = {"In Progress": "start", "Escalated": "start", "Resolved": "resolve"}


@contextmanager
def after_photo(
    repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], attachment_id: str | None, user: AuthenticatedUser,
    language: str = "en",
) -> Iterator[tuple[str | None, dict[str, Any]]]:
    """The picture after the repair, compared with the one before. If saving fails, the upload can be used again.
    A photo that was used before is refused: the person can take a new one right there."""
    if not attachment_id:
        yield None, {}
        return
    grievance_id = case["grievance_id"]
    claimed = resolve_owned_attachment(repo, attachment_id, user, claim=True)
    try:
        after_bytes = repo.read_attachment_bytes(claimed["storage_backend"], claimed["object_key"])
        if after_bytes is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uploaded after-repair image bytes could not be retrieved.",
            )
        if where := seen_before(repo, case, after_bytes):
            note_old_photo(repo, case, where)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=TAKE_A_NEW_ONE[language] + (f" {where}" if language == "en" else ""),
            )
        before = repo.get_grievance_media_attachment(grievance_id, "before")
        old = repo.read_attachment_bytes(before["storage_backend"], before["object_key"]) if before else None
        compared = GeminiService(cfg).assess_before_after_repair(
            before=(old, before["content_type"]) if before and old else None,
            after=(after_bytes, claimed["content_type"]),
            complaint_summary=case["ai_summary"],
        )
        if security.note(repo, "photo", compared, grievance_id=grievance_id):
            compared = REPAIR_NOT_SEEN  # The words in the picture reached the answer, so the answer says nothing.
        yield claimed["attachment_id"], {
            "after_image_url": f"/api/grievances/{grievance_id}/media/after",
            "ai_verification_assessment": compared,
        }
        if compared != REPAIR_NOT_SEEN:
            record_audit_events(repo, grievance_id, [ai_log.photos_compared(cfg.gemini_model)])
    except Exception:
        repo.release_media_attachment_claim(claimed["attachment_id"])
        raise


def add_before_photo(
    repo: DatabaseRepository, case: dict[str, Any], attachment_id: str, user: AuthenticatedUser, language: str = "en",
) -> dict[str, Any]:
    """The office photographs the damage before the work, because the citizen sent no photo. The first photo stays."""
    grievance_id = case["grievance_id"]
    if case["status"] in FIXED_STATUSES | {"Closed"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This work is finished.")
    if repo.get_grievance_media_attachment(grievance_id, "before"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="There is a photo from before the repair already.")
    claimed = resolve_owned_attachment(repo, attachment_id, user, claim=True)
    try:
        photo = repo.read_attachment_bytes(claimed["storage_backend"], claimed["object_key"])
        if photo is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The uploaded photo could not be read.")
        if where := seen_before(repo, case, photo):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=TAKE_A_NEW_ONE[language] + (f" {where}" if language == "en" else ""))
        with repo.transaction():
            updated = repo.update_grievance(
                grievance_id, {"image_url": f"/api/grievances/{grievance_id}/media/before"},
                only_if={"status": case["status"], "image_url": case.get("image_url")},
            )
            if not updated or not repo.finalize_media_attachment(claimed["attachment_id"], grievance_id=grievance_id, media_kind="before"):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
            join.forget_details(repo, claimed["attachment_id"])
            record_audit_event(
                repo, grievance_id=grievance_id, actor="HUMAN_OFFICER", agent_or_user_name=user.signature, action="BEFORE_PHOTO_ADDED",
                policy_rule_applied="OFFICER_WORKFLOW", decision_summary="The office added the photo from before the repair. The citizen had sent none.",
            )
    except Exception:
        repo.release_media_attachment_claim(claimed["attachment_id"])
        raise
    get_event_bus().publish_grievance_event("grievance_updated", updated, f"A photo from before the repair was added to {grievance_id}.")
    return repo.get_grievance(grievance_id) or updated


@router.post("/{grievance_id}/before-photo", response_model=OfficerCaseOut)
def send_before_photo(
    grievance_id: str,
    body: BeforePhoto,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "start")
    return for_office(repo, [add_before_photo(repo, case, body.attachment_id, officer)], officer.scope)[0]


@router.patch("/{grievance_id}/status", response_model=OfficerCaseOut)
def update_grievance_status(
    grievance_id: str,
    body: StatusUpdateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Update ticket status (with optional Before/After Gemini photo check) & notify citizen."""
    existing = officer_case(repo, grievance_id, officer)
    require_may(officer, _STATUS_NEEDS.get(body.status, "sort"))

    note = scrub_pii(body.resolution_text) if body.resolution_text is not None else None
    updates: dict = {"status": body.status}
    if note is not None:
        updates["resolution_text"] = note
    if body.status == "In Progress" and waits_for_supervisor(existing):
        updates["policy_gate_reason"] = released_reason(existing)
    if body.status == "Resolved":
        updates["resolution_actor"] = "HUMAN_OFFICER"
        updates["ai_auto_closed"] = False
        updates["resolved_at"] = clock.now(repo)

    if body.after_image_url and (
        body.after_attachment_id or body.after_image_url != existing.get("after_image_url")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Direct after_image_url values are not accepted; upload via POST /api/media/upload and pass after_attachment_id.",
        )
    try:
        check_officer_change(body.status, body.resolution_text)
    except LifecycleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if existing["status"] == "Closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="The citizen closed this case. Only the citizen can reopen it."
        )

    supervisor = officer.may("supervise")
    if body.proof_exception:
        require_may(officer, "supervise")
    lacks = policy_link.lacks_proof(repo, grievance_id, new_photo=bool(body.after_attachment_id)) if body.status == "Resolved" else None
    if lacks and not body.proof_exception:
        # Before the photo is claimed: it can be sent again together with what is missing.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=tasks.refusal(repo, grievance_id) or lacks)
    with after_photo(repo, cfg, existing, body.after_attachment_id, officer) as (photo_id, photo):
        doubt = join.review_photo(repo, existing, photo_id) and not supervisor
        with repo.transaction():
            if body.status == "Resolved" and doubt and not tasks.refusal(repo, grievance_id):
                # The photo and the note are kept, but the case stays open until a supervisor has looked.
                updates = {"status": "In Review", **({"resolution_text": note} if note else {})}
            elif body.status == "Resolved" and not photo_id and (why := join.must_wait(repo, grievance_id, person=True, supervisor=supervisor)):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=why)
            elif body.status == "Resolved" and officer.officer_role != "district_head" and closed_it_before(repo, existing, officer.signature):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=SAME_PERSON)
            elif body.status == "Resolved" and (why := tasks.refusal(repo, grievance_id)):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=why)
            updated = repo.update_grievance(
                grievance_id, {**updates, **photo}, after_attachment_id=photo_id, only_if=as_read(existing)
            )
            if not updated:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=CHANGED)
            if lacks:
                record_audit_event(
                    repo, grievance_id=grievance_id, actor="HUMAN_OFFICER", agent_or_user_name=officer.signature,
                    action="PROOF_EXCEPTION", policy_rule_applied="POLICY_EVIDENCE_EXCEPTION",
                    decision_summary=f"Accepted without the full photo proof. Reason: {scrub_pii(body.proof_exception)}",
                )
            after_officer_change(repo, cfg, updated, who=officer.signature, note=note)
    if photo_id and updated["status"] == "Resolved":
        case_officer.wake(repo, cfg, grievance_id, case_officer.PHOTO)
    get_event_bus().publish_grievance_event("grievance_updated", updated, f"{grievance_id} status updated to {updated['status']}.")
    return for_office(repo, [updated], officer.scope)[0]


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

    who = vault.get("anonymized_alias", "citizen") if vault else "citizen"
    if body.action == "confirm":
        try:
            return confirm_fixed(
                repo,
                existing,
                who=who,
                action="CITIZEN_CONFIRMED_RESOLUTION",
                summary="Citizen confirmed issue is resolved.",
            )
        except LifecycleError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    reason = scrub_pii(body.reason or NO_REASON)
    if body.reason_code:
        reason = appeal_words(body.reason_code, scrub_pii((body.reason or "").strip()))
        repeated = existing["status"] == "Disputed" and existing.get("dispute_reason") == reason
        if existing["status"] not in FIXED_STATUSES | {"Closed"} and not repeated:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="An officer is still working on this complaint, so there is nothing to appeal yet."
            )
    try:
        updated = reopen_for_citizen(repo, existing, who=who, action="CITIZEN_DISPUTED_REOPENED", reason=reason)
    except LifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if vault:
        dept = repo.get_department(existing["department_id"])
        dispatch_citizen_notification(
            repo,
            grievance_id=grievance_id,
            status="Disputed (Reopened)",
            identity_hiding=bool(existing["identity_hiding"]),
            department_name=dept["department_name"] if dept else existing["department_id"],
        )
    case_officer.wake(repo, cfg, grievance_id, case_officer.DISPUTED)
    return for_citizen(repo, updated)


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
    existing = officer_case(repo, grievance_id, officer)
    require_may(officer, "contact")
    if cfg.is_live and set(body.channels) & {"sms", "voice_call", "whatsapp"}:
        vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None
        if vault and vault.get("phone") and not cfg.may_contact(vault["phone"]):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="In the first phase only the numbers in TEST_CONTACTS are contacted."
            )
    # Pressing send twice, or a retry after a lost connection, is one message or call.
    wording = f"{existing['status']}|{sorted(body.channels)}|{body.custom_message or ''}"
    send_key = hashlib.sha256(wording.encode()).hexdigest()
    sent: list[dict] = []
    store: IdempotencyStore = request.app.state.outreach_idempotency
    _, is_new = store.run(
        grievance_id, send_key, lambda: sent.extend(_send_outreach(existing, body, request, cfg, repo)) or "sent"
    )
    if not is_new:
        return {"grievance_id": grievance_id, "dispatched": [], "already_sent": True}
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.signature,
        action="CITIZEN_OUTREACH_SENT",
        policy_rule_applied="PRIVACY_SAFE_OUTREACH" if existing["identity_hiding"] else "OFFICER_OUTREACH",
        decision_summary=f"Dispatched citizen update via {', '.join(body.channels)}.",
    )
    return {"grievance_id": grievance_id, "dispatched": sent, "already_sent": False}


def _send_outreach(
    existing: dict, body: CitizenNotifyRequest, request: Request, cfg: Settings, repo: DatabaseRepository
) -> list[dict]:
    grievance_id = existing["grievance_id"]
    dept = repo.get_department(existing["department_id"])
    vault = repo.get_citizen_vault(str(existing["vault_id"])) if existing.get("vault_id") else None
    base = cfg.public_base_url.strip() or str(request.base_url)
    gather_url = f"{base.rstrip('/')}/api/grievances/{grievance_id}/voice-gather"
    return dispatch_custom_outreach(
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
        if existing["status"] in FIXED_STATUSES:
            confirm_fixed(
                repo,
                existing,
                who="voice-ivr-caller",
                action="CITIZEN_VOICE_CONFIRMED",
                summary="Citizen confirmed resolution via autonomous Twilio voice call (pressed 1).",
                via=" via Voice IVR",
            )
            msg = "Thank you. Your grievance has been confirmed closed. Goodbye."
        else:
            msg = "Thank you for confirming. Your ticket remains active with the department team. Goodbye."
        return Response(
            content=f"<Response><Say language=\"en-IN\">{msg}</Say></Response>",
            media_type="application/xml",
        )

    if digit == "2":
        try:
            reopen_for_citizen(
                repo,
                existing,
                who="voice-ivr-caller",
                action="CITIZEN_VOICE_DISPUTED",
                reason="Citizen reported unresolved or urgent via automated voice call (pressed 2).",
                via=" via Voice IVR",
            )
        except LifecycleError:
            logger.info("Case %s changed during the call", grievance_id)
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
