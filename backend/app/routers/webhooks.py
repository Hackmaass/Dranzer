"""Signed messages from department systems."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError

from app.agents import case_officer
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.extensions.join import keep_details, must_wait, review_photo
from app.schemas import WorkOrderCompletionRequest
from app.security import scrub_pii
from app.services.audit_service import record_audit_event
from app.services.case_lifecycle import pass_claim
from app.services.event_bus import get_event_bus
from app.services.routing_service import gives_ai_orders
from app.services.photo_proof import keep_photo, note_old_photo, read_photo, seen_before
from app.services.webhook_service import COMPLETED, HELD, webhook_signature_valid

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


async def signed_body(request: Request, cfg: Settings = Depends(get_settings)) -> bytes:
    body = await request.body()
    if not webhook_signature_valid(
        body,
        request.headers.get("X-Nivaran-Timestamp", ""),
        request.headers.get("X-Nivaran-Signature", ""),
        cfg.work_order_webhook_secret.strip(),
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")
    return body


@router.post("/work-orders/{work_order_id}/complete")
def complete_work_order(
    work_order_id: str,
    body: bytes = Depends(signed_body),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """The department reports the work done. The citizen still has to confirm before it closes."""
    try:
        report = WorkOrderCompletionRequest.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="A short summary is required.") from exc
    order = repo.get_work_order(work_order_id)
    case = repo.get_grievance(order["grievance_id"]) if order else None
    if not order or not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found")
    if order["dispatch_status"] == HELD:
        raise HTTPException(status_code=409, detail="This work order was never released.")
    photo_id = old_photo = None
    if report.photo and order["dispatch_status"] != COMPLETED:
        photo = read_photo(report.photo)
        old_photo = seen_before(repo, case, photo.data)
        photo_id = None if old_photo else keep_photo(repo, order["department_id"], photo)
        keep_details(repo, photo_id, photo)
        review_photo(repo, case, photo_id)
    try:
        # Saved together: after a failure the department can report again.
        with repo.transaction():
            answer, case = _record_report(repo, cfg, order, scrub_pii(report.summary), photo_id, old_photo)
    except Exception:
        if photo_id:
            repo.release_media_attachment_claim(photo_id)
        raise
    if not answer["repeated"]:
        get_event_bus().publish_grievance_event(
            "grievance_updated", case, f"Department reported work done on {case['grievance_id']}."
        )
    return answer


def _record_report(
    repo: DatabaseRepository, cfg: Settings, order: dict, summary: str, photo_id: str | None, old_photo: str | None
) -> tuple[dict, dict]:
    """``old_photo``: where the photo of this report was used before. Then the report alone solves nothing."""
    case = repo.get_grievance(order["grievance_id"])
    if not repo.update_work_order_status(str(order["work_order_id"]), COMPLETED):
        return {"grievance_id": case["grievance_id"], "status": case["status"], "repeated": True}, case

    # A sensitive case, or one the citizen reopened, waits for an officer to check the claim.
    # So does a late report on an old order, when new work was started since.
    released = [w for w in repo.list_work_orders(case["grievance_id"]) if w["dispatch_status"] != HELD]
    newest = str(released[0]["work_order_id"]) == str(order["work_order_id"])
    resolves = newest and case["status"] == "In Progress" and not (case["sensitive"] or case["identity_hiding"])
    if photo_id and newest:
        url = f"/api/grievances/{case['grievance_id']}/media/after"
        case = repo.update_grievance(case["grievance_id"], {"after_image_url": url}, after_attachment_id=photo_id) or case
    resolves = resolves and not must_wait(repo, case["grievance_id"]) and (cfg.case_officer or not gives_ai_orders(summary))
    if old_photo:
        # The agent asks for a better proof first. Without it a person has to look now.
        note_old_photo(repo, case, old_photo, alert=not cfg.case_officer)
        resolves = resolves and cfg.case_officer
    if resolves and not cfg.case_officer:
        case = pass_claim(repo, case, summary) or case
    record_audit_event(
        repo,
        grievance_id=case["grievance_id"],
        actor="HUMAN_OFFICER",
        agent_or_user_name=f"department-webhook:{order['department_id']}",
        action="DEPARTMENT_REPORTED_COMPLETE",
        policy_rule_applied=(
            "OFFICER_CHECK_REQUIRED" if not resolves
            else "CASE_OFFICER_CHECK" if cfg.case_officer else "CITIZEN_CONFIRMATION_REQUIRED"
        ),
        decision_summary=summary,
        metadata={"work_order_id": str(order["work_order_id"]), "photo": "old" if old_photo else "new" if photo_id else None,
                  "old_photo": old_photo},
    )
    if newest:
        repo.after_commit(lambda: case_officer.wake(repo, cfg, case["grievance_id"], case_officer.CLAIM))
    return {"grievance_id": case["grievance_id"], "status": case["status"], "repeated": False}, case
