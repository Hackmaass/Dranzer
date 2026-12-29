"""Officer / Admin Command Centre endpoints (queue, duplicates, SLA alerts, GIS hotspots, audit)."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.agents.graph import run_grievance_pipeline
from app.agents import case_officer
from app.config import Settings, get_settings
from app.db import DatabaseRepository, get_repo
from app.schemas import (
    CommandAssistantRequest,
    DuplicateGroupUpdateRequest,
    OfficerCaseOut,
    WorkOrderCreateRequest,
)
from app.security import AuthenticatedUser, generate_anon_alias, limit_ai_use, mask_contact, require_officer, scrub_pii
from app.services.access import can_open, officer_case, require_may, require_mover, require_supervisor
from app.services.audit_service import record_audit_event, verify_audit_chain
from app.services.information_service import official_answer
from app.services.command_assistant import answer_command_query
from app.services.embedding_service import EmbeddingService
from app.services import update_calls
from app.services.event_bus import get_event_bus
from app.services.gemini_service import GeminiService
from app.services.holds import waits_for_supervisor
from app.services.geo_service import TALUKA_CENTROIDS
from app.services.notification_service import (
    build_autonomous_call_script,
    build_safe_notification_body,
)
from app.services.office_view import for_office
from app.services.officer_accounts import session_is_open
from app.services.open_links import contact_of, map_link
from app.services.roles import EVERYTHING, Scope
from app.services.sla_service import sweep_open_grievances
from app.services.webhook_service import (
    DELIVERED,
    HELD,
    PENDING,
    REPLACED,
    SIMULATED,
    active_work_orders,
    dispatch_department_work_order,
    retry_failed_work_order,
)

router = APIRouter(prefix="/api", tags=["admin"])


def _attach_aliases(repo: DatabaseRepository, rows: list[dict]) -> list[dict]:
    missing = [r for r in rows if not r.get("anonymized_alias") and r.get("vault_id")]
    aliases = repo.get_vault_aliases([str(r["vault_id"]) for r in missing])
    for row in missing:
        row["anonymized_alias"] = aliases.get(str(row["vault_id"]), "ANON")
    return rows


@router.get("/admin/queue", response_model=list[OfficerCaseOut])
def get_admin_queue(
    department_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    sensitive: bool | None = Query(default=None),
    sla_alert_status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Return masked officer queue with AI explanation, confidence, and policy-gate reason."""
    rows = repo.list_grievances(
        scope=officer.scope,
        department_id=department_id,
        status=status_filter,
        priority=priority,
        sensitive=sensitive,
        sla_alert_status=sla_alert_status,
        limit=limit,
        offset=offset,
    )
    return for_office(repo, _attach_aliases(repo, rows), officer.scope)


@router.get("/admin/performance")
def get_performance(
    request: Request,
    officer: AuthenticatedUser = Depends(require_officer),
) -> dict:
    """Slowest routes first, measured since this server started."""
    return {"routes": request.app.state.request_metrics.snapshot()}


@router.get("/admin/analytics")
def get_admin_analytics(
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Department, taluka-area, and issue-category volume & attention breakdown."""
    return repo.get_command_analytics(officer.scope)


@router.get("/admin/grievances/{grievance_id}/full")
def get_full_ticket_dossier(
    grievance_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return every related record for a grievance: policy rule, department, precedents, cluster, logs."""
    g = officer_case(repo, grievance_id, officer)

    vault = repo.get_citizen_vault(str(g["vault_id"])) if g.get("vault_id") else None
    g["anonymized_alias"] = vault.get("anonymized_alias") if vault else "ANON"
    for_office(repo, [g], officer.scope)

    cat = repo.get_category(g["category_id"])
    dept = repo.get_department(g["department_id"])

    ref_ids = [
        r["grievance_id"] if isinstance(r, dict) else str(r)
        for r in (g.get("retrieved_case_ids") or [])
    ]
    precedents = repo.get_historical_grievances_by_ids(ref_ids)
    sim_by_id = {
        (r["grievance_id"] if isinstance(r, dict) else str(r)): (
            r.get("similarity") if isinstance(r, dict) else None
        )
        for r in (g.get("retrieved_case_ids") or [])
    }
    for p in precedents:
        p["similarity"] = sim_by_id.get(p["grievance_id"])

    duplicate_cluster = None
    if g.get("duplicate_group_id"):
        groups = repo.list_duplicate_groups(officer.scope)
        duplicate_cluster = next(
            (grp for grp in groups if str(grp["group_id"]) == str(g["duplicate_group_id"])),
            None,
        )

    sla_stats = repo.get_historical_sla_stats().get(g["category_id"])

    vault_summary = {
        "anonymized_alias": vault.get("anonymized_alias") if vault else "ANON",
        "has_phone": bool(vault and vault.get("phone")),
        "has_email": bool(vault and vault.get("email")),
        "masked_phone": mask_contact(vault.get("phone")) if vault and vault.get("phone") else None,
        "masked_email": mask_contact(vault.get("email")) if vault and vault.get("email") else None,
        "identity_protected": bool(g.get("identity_hiding") or g.get("sensitive")),
    }

    audit_logs = repo.list_audit_logs(grievance_id=grievance_id, limit=100)
    # The reasons as they were when the priority was set, not a fresh guess.
    explained = next(
        (
            log["metadata"]["priority"]
            for log in reversed(audit_logs)
            if isinstance(log.get("metadata"), dict) and log["metadata"].get("priority")
        ),
        None,
    )
    return {
        "grievance": g,
        "priority_explained": explained,
        "category": cat,
        "department": dept,
        "vault_summary": vault_summary,
        "contact": contact_of(repo, g, vault),
        "map_link": map_link(g),
        "work_order_email": cfg.work_order_email_to.strip(),
        "historical_precedents": precedents,
        "duplicate_cluster": duplicate_cluster,
        "work_orders": repo.list_work_orders(grievance_id=grievance_id),
        "notifications": repo.list_notifications(grievance_id=grievance_id),
        "audit_logs": audit_logs,
        "category_historical_stats": sla_stats,
    }


@router.get("/admin/outreach-status")
def get_outreach_status(
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return channel configuration status & recent outreach logs without exposing secrets."""
    live_mode = cfg.notification_mode.lower() == "live"
    return {
        "notification_mode": cfg.notification_mode,
        "whatsapp_configured": bool(
            live_mode and cfg.whatsapp_access_token and cfg.whatsapp_phone_number_id
        ),
        "twilio_configured": bool(
            live_mode
            and cfg.twilio_account_sid
            and cfg.twilio_auth_token
            and cfg.twilio_from_number
        ),
        "elevenlabs_configured": cfg.has_elevenlabs,
        "recent_notifications": repo.list_notifications(scope=officer.scope)[:50],
    }


@router.get("/admin/grievances/{grievance_id}/voice-preview")
def preview_autonomous_voice_call(
    grievance_id: str,
    custom_message: str | None = Query(default=None),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return the spoken call script and text preview for the Autonomous Calling Agent."""
    g = officer_case(repo, grievance_id, officer)
    dept = repo.get_department(g["department_id"])
    dept_name = dept["department_name"] if dept else g["department_id"]
    vault = repo.get_citizen_vault(str(g["vault_id"])) if g.get("vault_id") else None
    protected = bool(g.get("identity_hiding") or g.get("sensitive"))
    call_script = build_autonomous_call_script(
        grievance=g,
        department_name=dept_name,
        custom_message=custom_message,
    )
    short_msg = build_safe_notification_body(
        grievance_id=grievance_id,
        status=g["status"],
        identity_hiding=protected,
        department_name=dept_name,
    )
    return {
        "grievance_id": grievance_id,
        "protected_mode": protected,
        "department_name": dept_name,
        "call_script": call_script,
        "whatsapp_preview": short_msg,
        "masked_phone": mask_contact(vault.get("phone")) if vault and vault.get("phone") else None,
        "masked_email": mask_contact(vault.get("email")) if vault and vault.get("email") else None,
    }


@router.post("/admin/assistant", dependencies=[Depends(limit_ai_use)])
def query_command_assistant(
    body: CommandAssistantRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Conversational Command Assistant querying live queue, teams, precedents & rules."""
    if body.active_grievance_id:
        officer_case(repo, body.active_grievance_id, officer)
    return answer_command_query(
        repo,
        cfg,
        question=body.question,
        active_grievance_id=body.active_grievance_id,
        scope=officer.scope,
        history=[t.model_dump() for t in body.history],
    )


@router.get("/admin/duplicates")
def list_duplicate_clusters(
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Return all duplicate incident clusters with preserved individual ticket IDs."""
    return repo.list_duplicate_groups(officer.scope)


@router.patch("/admin/duplicates/{group_id}")
def update_duplicate_cluster(
    group_id: str,
    body: DuplicateGroupUpdateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Confirm or dismiss a suggested duplicate group without merging tickets."""
    def group_for(scope: Scope) -> dict:
        groups = repo.list_duplicate_groups(scope)
        return next((g for g in groups if str(g["group_id"]) == str(group_id)), {"tickets": []})

    require_may(officer, "groups")
    if len(group_for(EVERYTHING)["tickets"]) != len(group_for(officer.scope)["tickets"]):
        require_supervisor(officer)  # The group also holds a case that this officer may not see.
    updated = repo.update_duplicate_group_status(group_id, body.status)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Duplicate group not found"
        )
    tickets = group_for(EVERYTHING)["tickets"]
    for t in tickets:
        record_audit_event(
            repo,
            grievance_id=t["grievance_id"],
            actor="HUMAN_OFFICER",
            agent_or_user_name=officer.signature,
            action=f"DUPLICATE_GROUP_{body.status}",
            policy_rule_applied="NO_SILENT_MERGE",
            decision_summary=(
                f"Officer marked duplicate cluster {group_id} as {body.status}; "
                "individual ticket ID preserved."
            ),
        )
    get_event_bus().publish(
        "duplicate_group_updated",
        {
            "group_id": str(group_id),
            "department_id": officer.department_id,
            "status": body.status,
            "message": f"Duplicate cluster {str(group_id)[:8]} marked {body.status}.",
        },
        cases=[case for t in tickets if (case := repo.get_grievance(t["grievance_id"]))],
    )
    return updated


@router.delete("/admin/duplicates/{group_id}/cases/{grievance_id}")
def remove_case_from_group(
    group_id: str,
    grievance_id: str,
    reason: str = Query(default="It is a separate problem.", min_length=3, max_length=300),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Take one case out of a group. The case itself does not change."""
    case = officer_case(repo, grievance_id, officer)
    require_may(officer, "groups")
    if str(case.get("duplicate_group_id")) != group_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This case is not in that group.")
    updated = repo.update_grievance(grievance_id, {"duplicate_group_id": None})
    record_audit_event(
        repo,
        grievance_id=grievance_id,
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.signature,
        action="REMOVED_FROM_GROUP",
        policy_rule_applied="NO_SILENT_MERGE",
        decision_summary=scrub_pii(f"Taken out of group {group_id}: {reason}"),
    )
    if updated:
        get_event_bus().publish_grievance_event("grievance_updated", updated, f"{grievance_id} is now separate.")
    return updated or case


@router.get("/admin/sla-alerts")
def get_sla_alerts(
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return proactive SLA breach/escalation alerts and historical dept/category baselines."""
    all_live = _attach_aliases(repo, repo.list_grievances(scope=officer.scope, limit=None))
    alerts = [
        g for g in all_live if g.get("sla_alert_status") in {"AT_RISK", "BREACHED", "ESCALATED"}
    ]
    stats = repo.get_historical_sla_stats()
    return {
        "alerts": for_office(repo, alerts, officer.scope),
        "historical_category_stats": stats,
    }


@router.get("/admin/supervisor-alerts")
def list_supervisor_alerts(
    include_seen: bool = Query(default=False),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Late cases that wait for the supervisor. They stay here until marked as seen."""
    require_supervisor(officer)
    return repo.list_supervisor_alerts(include_seen=include_seen)


@router.post("/admin/supervisor-alerts/{alert_id}/acknowledge")
def acknowledge_supervisor_alert(
    alert_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    require_supervisor(officer)
    alert = repo.acknowledge_supervisor_alert(alert_id, officer.signature)
    if not alert:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This alert was already seen.")
    record_audit_event(
        repo,
        grievance_id=alert["grievance_id"],
        actor="HUMAN_OFFICER",
        agent_or_user_name=officer.signature,
        action="SUPERVISOR_ALERT_SEEN",
        policy_rule_applied="PROACTIVE_SLA_WATCHDOG",
        decision_summary=f"Supervisor saw the {alert['level']} alert.",
    )
    return alert


@router.post("/admin/notifications/{notification_id}/retry")
def retry_message(
    notification_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Make a call again that certainly did not get through. One that may have been heard is never repeated."""
    row = repo.get_notification(notification_id=notification_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    case = officer_case(repo, row["grievance_id"], officer)
    require_may(officer, "contact")
    if row["channel"] != update_calls.CHANNEL:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a call can be tried again.")
    try:
        again = update_calls.call(repo, cfg, case)
    except update_calls.CallRefused as reason:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(reason)) from None
    return {"id": notification_id, "status": again["status"]}


@router.post("/admin/work-orders/{work_order_id}/retry")
def retry_work_order(
    work_order_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Send a failed work order again under the same number."""
    row = repo.get_work_order(work_order_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found")
    officer_case(repo, row["grievance_id"], officer)
    require_may(officer, "order")
    outcome = retry_failed_work_order(repo, cfg, row)
    if not outcome:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a failed work order can be sent again.")
    return {"work_order_id": work_order_id, "dispatch_status": outcome}


@router.post("/admin/work-orders/{work_order_id}/release")
def release_work_order(
    work_order_id: str,
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Send the order that the Case Officer agent proposed. It replaces the open order of this case."""
    row = repo.get_work_order(work_order_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Work order not found")
    case = officer_case(repo, row["grievance_id"], officer)
    require_may(officer, "order")
    with repo.transaction():
        case = repo.get_grievance(case["grievance_id"])
        if case["status"] not in {"In Progress", "Escalated"} or waits_for_supervisor(case):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Start the work on this case first.")
        ask = row["webhook_payload"].get("ask")
        department = repo.get_department(case["department_id"])
        if not ask or not department or not repo.update_work_order_status(work_order_id, REPLACED, only_from=HELD):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order does not wait for an officer.")
        for order in active_work_orders(repo, case["grievance_id"]):
            repo.update_work_order_status(str(order["work_order_id"]), REPLACED)
        sent = dispatch_department_work_order(
            repo, grievance_id=case["grievance_id"], department=department, category_id=case["category_id"],
            priority=case["priority"], taluka=case["broad_location_taluka"], locality=case["broad_location_locality"],
            policy_gate_reason=case["policy_gate_reason"], sla_alert_status=case["sla_alert_status"],
            created_by="HUMAN_OFFICER", ask=ask, settings=cfg,
        )
        record_audit_event(
            repo, grievance_id=case["grievance_id"], actor="HUMAN_OFFICER", agent_or_user_name=officer.signature,
            action="PROPOSED_ORDER_RELEASED", policy_rule_applied="OFFICER_ACTION",
            decision_summary=f"Sent the proposed order to {department['department_name']}. It replaces the open one.",
        )
    get_event_bus().publish_grievance_event("grievance_updated", case, f"The proposed order for {case['grievance_id']} was sent.")
    return {"work_order_id": str(sent["work_order_id"]), "dispatch_status": sent["dispatch_status"]}


@router.post("/admin/sla-sweep")
def run_sla_sweep_now(
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Scan open grievances immediately for approaching or breached SLA deadlines."""
    result = sweep_open_grievances(repo)
    case_officer.after_sweep(repo, cfg, result["escalated_ids"])
    if not officer.scope.everything:
        for name in ("escalated_ids", "failed_ids"):
            result[name] = [gid for gid in result[name] if (case := repo.get_grievance(gid)) and can_open(officer, case)]
    return result


def event_visible(officer: AuthenticatedUser, event: dict) -> bool:
    """An officer only hears about the own cases. An update about no case is for the supervisors."""
    return officer.scope.everything or any(officer.scope.allows(case) for case in event["cases"])


def event_for_screen(event: dict) -> dict:
    return {key: value for key, value in event.items() if key != "cases"}


@router.get("/admin/events")
async def stream_admin_events(
    request: Request,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> StreamingResponse:
    """Stream real-time Command Centre grievance & SLA events over Server-Sent Events (SSE)."""
    bus = get_event_bus()
    sub_id, queue = bus.subscribe()

    async def event_stream():
        idle_ticks = 0
        try:
            hello = {
                "id": "connected",
                "type": "connected",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": {"subscribers": bus.subscriber_count},
            }
            yield f"event: connected\ndata: {json.dumps(hello)}\n\n"
            while True:
                if await request.is_disconnected() or not await asyncio.to_thread(session_is_open, repo, officer.session):
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=1.0)
                    idle_ticks = 0
                    if not event_visible(officer, ev):
                        continue
                    yield f"id: {ev['id']}\nevent: {ev['type']}\ndata: {json.dumps(event_for_screen(ev))}\n\n"
                except asyncio.TimeoutError:
                    idle_ticks += 1
                    if idle_ticks >= 20:
                        idle_ticks = 0
                        yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(sub_id)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/admin/hotspots")
def get_gis_hotspots(
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    """Complaints per taluka for the map (sensitive cases strictly taluka-level)."""
    historical = repo.list_historical_grievances(limit=1000, scope=officer.scope)
    live = repo.list_grievances(scope=officer.scope, limit=None)

    buckets: dict[str, dict] = {
        taluka: {
            "taluka": taluka,
            "lat": lat,
            "lng": lng,
            "historical_count": 0,
            "live_count": 0,
            "sensitive_count": 0,
            "escalated_count": 0,
            "civic_pins": [],
        }
        for taluka, (lat, lng) in TALUKA_CENTROIDS.items()
    }

    for row in historical:
        t = row["broad_location_taluka"]
        if t in buckets:
            buckets[t]["historical_count"] += 1

    for row in live:
        t = row["broad_location_taluka"]
        if t not in buckets:
            continue
        buckets[t]["live_count"] += 1
        if row.get("sensitive"):
            buckets[t]["sensitive_count"] += 1
        if row.get("sla_alert_status") in {"AT_RISK", "BREACHED", "ESCALATED"}:
            buckets[t]["escalated_count"] += 1
        # Privacy rule: never emit pinpoint coordinates for identity_hiding/sensitive reports
        if (
            not row.get("identity_hiding")
            and not row.get("sensitive")
            and row.get("geo_lat") is not None
            and row.get("geo_lng") is not None
        ):
            buckets[t]["civic_pins"].append(
                {
                    "grievance_id": row["grievance_id"],
                    "category_id": row["category_id"],
                    "locality": row["broad_location_locality"],
                    "status": row["status"],
                    "lat": row["geo_lat"],
                    "lng": row["geo_lng"],
                }
            )

    return list(buckets.values())


def _group_work_order(repo: DatabaseRepository, case: dict) -> str | None:
    """Another case in the same confirmed group that already has active work."""
    group_id = str(case.get("duplicate_group_id") or "")
    group = next((g for g in repo.list_duplicate_groups() if str(g["group_id"]) == group_id), None)
    if not group or group["status"] != "CONFIRMED":
        return None
    for ticket in group["tickets"]:
        if ticket["grievance_id"] == case["grievance_id"]:
            continue
        orders = repo.list_work_orders(grievance_id=ticket["grievance_id"])
        if any(o["dispatch_status"] in {SIMULATED, PENDING, DELIVERED} for o in orders):
            return str(ticket["grievance_id"])
    return None


@router.post("/work-orders", status_code=status.HTTP_201_CREATED)
def create_manual_work_order(
    body: WorkOrderCreateRequest,
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Create a mock department work-order manually from the Officer Command Centre."""
    g = officer_case(repo, body.grievance_id, officer)
    require_may(officer, "order")
    if waits_for_supervisor(g):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case alleges bribery. Start it or give it to a department first.",
        )
    notes = scrub_pii(body.notes)
    other = _group_work_order(repo, g)
    if other:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Work for this problem was already sent under {other}. Take this case out of the group if it is separate.",
        )
    dept_id = body.department_id or g["department_id"]
    require_mover(officer, g, dept_id)
    dept = repo.get_department(dept_id)
    if not dept:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department_id")

    with repo.transaction():
        if any(w["department_id"] == dept_id for w in active_work_orders(repo, g["grievance_id"])):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="This department already has an active work order for this case."
            )
        wo = dispatch_department_work_order(
            repo,
            grievance_id=g["grievance_id"],
            department=dept,
            category_id=g["category_id"],
            priority=g["priority"],
            taluka=g["broad_location_taluka"],
            locality=g["broad_location_locality"],
            policy_gate_reason=g["policy_gate_reason"],
            sla_alert_status=g["sla_alert_status"],
            created_by="HUMAN_OFFICER",
            notes=notes,
        )
        record_audit_event(
            repo,
            grievance_id=g["grievance_id"],
            actor="HUMAN_OFFICER",
            agent_or_user_name=officer.signature,
            action="MANUAL_WORK_ORDER_DISPATCHED",
            policy_rule_applied="OFFICER_ACTION",
            decision_summary=f"Dispatched work-order to {dept['mock_webhook_id']}: {notes}",
        )
    get_event_bus().publish(
        "work_order_created",
        {
            "grievance_id": g["grievance_id"],
            "department_id": g["department_id"],
            "mock_webhook_id": dept["mock_webhook_id"],
            "message": f"Work-order dispatched for {g['grievance_id']} ({dept['department_name']}).",
        },
        cases=[g],
    )
    return wo


@router.get("/admin/work-orders")
def list_work_orders(
    grievance_id: str | None = Query(default=None),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    return repo.list_work_orders(grievance_id=grievance_id, scope=officer.scope)


@router.get("/admin/notifications")
def list_notifications(
    grievance_id: str | None = Query(default=None),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> list[dict]:
    return repo.list_notifications(grievance_id=grievance_id, scope=officer.scope)


@router.get("/audit-logs")
def get_audit_logs(
    grievance_id: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    officer: AuthenticatedUser = Depends(require_officer),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Return tamper-evident audit logs and verify SHA-256 chain integrity."""
    logs = repo.list_audit_logs(
        grievance_id=grievance_id, limit=limit, scope=officer.scope
    )
    return {
        "chain_valid": verify_audit_chain(repo.audit_chain()),
        "count": len(logs),
        "logs": logs,
    }


@router.post("/admin/demo-scenarios", status_code=status.HTTP_201_CREATED)
def run_mandatory_demo_scenarios(
    officer: AuthenticatedUser = Depends(require_officer),
    cfg: Settings = Depends(get_settings),
    repo: DatabaseRepository = Depends(get_repo),
) -> dict:
    """Run the three HackFusion 4.0 stories through the real steps: automatic, sensitive, repeated and late."""
    require_supervisor(officer)
    gemini = GeminiService(cfg)
    embedder = EmbeddingService(cfg)

    scenarios = [
        {
            "label": "Simple question answered automatically (C001)",
            "category_id": "C001",
            "raw_complaint_text": "Which department handles potholes?",
            "english_complaint_text": "Which department handles potholes?",
            "original_language": "en",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "anonymous": False,
            "confidence": 0.94,
        },
        {
            "label": "Routine case sent to Public Works at once (C001 Pothole)",
            "category_id": "C001",
            "raw_complaint_text": "Large potholes on main road near Vazirabad Chowk causing traffic delays.",
            "english_complaint_text": "Large potholes on main road near Vazirabad Chowk causing traffic delays.",
            "original_language": "en",
            "taluka": "Nanded",
            "locality": "Vazirabad",
            "geo_lat": 19.1462,
            "geo_lng": 77.3195,
            "anonymous": False,
            "confidence": 0.94,
        },
        {
            "label": "Sensitive Human-Only Case (C017 Women Safety)",
            "category_id": "C017",
            "raw_complaint_text": "Urgent women safety and harassment concern near bus stand in Bhokar Town.",
            "english_complaint_text": "Urgent women safety and harassment concern near bus stand in Bhokar Town.",
            "original_language": "en",
            "taluka": "Bhokar",
            "locality": "Bhokar Town",
            "geo_lat": 19.2189,
            "geo_lng": 77.6760,
            "anonymous": True,
            "confidence": 0.95,
        },
        {
            "label": "Duplicate + SLA Escalation Ticket A (C003 Pipeline Leakage)",
            "category_id": "C003",
            "raw_complaint_text": "Drinking water pipeline leaking heavily near CIDCO sector 3 road.",
            "english_complaint_text": "Drinking water pipeline leaking heavily near CIDCO sector 3 road.",
            "original_language": "en",
            "taluka": "Nanded",
            "locality": "CIDCO",
            "geo_lat": 19.1602,
            "geo_lng": 77.3351,
            "anonymous": False,
            "confidence": 0.92,
        },
        {
            "label": "Duplicate + SLA Escalation Ticket B (C003 Pipeline Leakage)",
            "category_id": "C003",
            "raw_complaint_text": "Major water pipeline leakage near CIDCO sector 3 road wasting water.",
            "english_complaint_text": "Major water pipeline leakage near CIDCO sector 3 road wasting water.",
            "original_language": "en",
            "taluka": "Nanded",
            "locality": "CIDCO",
            "geo_lat": 19.1604,
            "geo_lng": 77.3353,
            "anonymous": False,
            "confidence": 0.91,
        },
    ]

    # Pre-allocate vaults and sequential ticket IDs cleanly before running concurrent pipelines
    prepared = []
    for item in scenarios:
        alias = generate_anon_alias()
        vault_id = repo.create_citizen_vault(
            auth_user_id=None,
            anonymized_alias=alias,
            full_name=None if item["anonymous"] else "Demo Citizen",
            phone=None if item["anonymous"] else "+919876543210",
            email=None,
            precise_address=None,
            precise_lat=item["geo_lat"],
            precise_lng=item["geo_lng"],
        )
        gid = repo.next_grievance_id()
        prepared.append((item, alias, vault_id, gid))

    def _run_one(entry: tuple[dict, str, str, str]) -> dict:
        item, alias, vault_id, gid = entry
        state = run_grievance_pipeline(
            repo=repo,
            settings=cfg,
            gemini=gemini,
            embedder=embedder,
            initial_state={
                "grievance_id": gid,
                "vault_id": vault_id,
                "anonymized_alias": alias,
                "citizen_phone": None if item["anonymous"] else "+919876543210",
                "citizen_email": None,
                "anonymous": item["anonymous"],
                "original_language": item["original_language"],
                "raw_complaint_text": item["raw_complaint_text"],
                "english_complaint_text": item["english_complaint_text"],
                "category_id": item["category_id"],
                "broad_location_taluka": item["taluka"],
                "broad_location_locality": item["locality"],
                "geo_lat": item["geo_lat"],
                "geo_lng": item["geo_lng"],
                "sentiment": "Urgent" if item["anonymous"] else "Concerned",
                "confidence_score": item["confidence"],
                "official_answer": official_answer(
                    raw_text=item["raw_complaint_text"],
                    english_text=item["english_complaint_text"],
                    category=repo.get_category(item["category_id"]),
                    categories=repo.get_categories(),
                    departments=repo.get_departments(),
                    language=item["original_language"],
                    has_photo=False,
                ),
            },
        )
        return {"scenario": item["label"], "grievance": state["persisted_grievance"]}

    # The last one repeats the one before it, so it must find that case already saved.
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(_run_one, prepared[:-1]))
    results.append(_run_one(prepared[-1]))

    get_event_bus().publish(
        "demo_scenarios_created",
        {
            "created_count": len(results),
            "grievance_ids": [r["grievance"]["grievance_id"] for r in results],
            "message": f"Added {len(results)} demonstration grievances to the live queue.",
        },
    )
    return {"created_count": len(results), "scenarios": results}
