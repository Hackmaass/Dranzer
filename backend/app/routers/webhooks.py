"""Signed messages from department systems."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import WorkOrderCompletionRequest
from app.security import scrub_pii
from app.services.audit_service import record_audit_event
from app.services.event_bus import get_event_bus
from app.services.notification_service import dispatch_citizen_notification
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
    # Saved together: after a failure the department can report again.
    with repo.transaction():
        answer, case = _record_report(repo, cfg, order, scrub_pii(report.summary))
    if not answer["repeated"]:
        get_event_bus().publish_grievance_event(
            "grievance_updated", case, f"Department reported work done on {case['grievance_id']}."
        )
    return answer


def _record_report(repo: DatabaseRepository, cfg: Settings, order: dict, summary: str) -> tuple[dict, dict]:
    case = repo.get_grievance(order["grievance_id"])
    if not repo.update_work_order_status(str(order["work_order_id"]), COMPLETED):
        return {"grievance_id": case["grievance_id"], "status": case["status"], "repeated": True}, case

    # A sensitive case, or one the citizen reopened, waits for an officer to check the claim.
    # So does a late report on an old order, when new work was started since.
    released = [w for w in repo.list_work_orders(case["grievance_id"]) if w["dispatch_status"] != HELD]
    newest = str(released[0]["work_order_id"]) == str(order["work_order_id"])
    resolves = newest and case["status"] == "In Progress" and not (case["sensitive"] or case["identity_hiding"])
    if resolves:
        case = repo.update_grievance(
            case["grievance_id"],
            {
                "status": "Resolved",
                "resolution_text": summary,
                "resolution_actor": "HUMAN_OFFICER",
                "resolved_at": datetime.now(timezone.utc),
            },
        ) or case
    record_audit_event(
        repo,
        grievance_id=case["grievance_id"],
        actor="HUMAN_OFFICER",
        agent_or_user_name=f"department-webhook:{order['department_id']}",
        action="DEPARTMENT_REPORTED_COMPLETE",
        policy_rule_applied="CITIZEN_CONFIRMATION_REQUIRED" if resolves else "OFFICER_CHECK_REQUIRED",
        decision_summary=summary,
        metadata={"work_order_id": str(order["work_order_id"])},
    )
    if resolves:
        vault = repo.get_citizen_vault(str(case["vault_id"])) if case.get("vault_id") else None
        department = repo.get_department(case["department_id"])
        if vault:
            dispatch_citizen_notification(
                repo,
                cfg,
                grievance_id=case["grievance_id"],
                status="Resolved",
                identity_hiding=False,
                department_name=department["department_name"] if department else case["department_id"],
                phone=vault.get("phone"),
                email=vault.get("email"),
            )
    return {"grievance_id": case["grievance_id"], "status": case["status"], "repeated": False}, case
