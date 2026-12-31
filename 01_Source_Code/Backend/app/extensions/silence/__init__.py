"""Extension 5: silent citizens — waiting state, 24h/72h in-app reminders, and unfinished report resume.

Rules:
- First reminder after 24 h, second after 72 h, in the chosen language, in the app only. Then stop.
- Reminder key is ``target|question|number`` so duplicate sweeps or parallel threads send each reminder once.
- Urgent or protected cases go to a person at the first missed reply (24 h), with no case words leaked.
- An answer ends reminders. Silence NEVER closes a case and NEVER counts as "fixed".
- An unfinished report reopens at the same question for the citizen who started it.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import clock, escalation, store
from app.extensions.hooks import on
from app.services import ai_log
from app.services.audit_service import record_audit_events
from app.services.event_bus import get_event_bus
from app.services.holds import is_private, waits_for_supervisor

WAIT = "silence_wait"
REMINDER = "silence_reminder"
DRAFT = "silence_draft"
SCHEDULE = ((1, 24), (2, 72))  # (reminder_number, hours_after_waiting_started)
QUESTIONS = ("fixed", "missing_detail", "unfinished_report")
SAFE_LANGS = ("mr", "hi", "en")

_PROTECTED_TEXT = {
    "mr": "तक्रारसाथी अ‍ॅपमध्ये तुमच्यासाठी एक संदेश आहे. उत्तर देण्यासाठी अ‍ॅप सुरक्षितपणे उघडा.",
    "hi": "तक्रारसाथी ऐप में आपके लिए एक संदेश है। जवाब देने के लिए ऐप सुरक्षित रूप से खोलें।",
    "en": "You have a message waiting in the Takrarsathi app. Open it securely to reply.",
}

_REMINDER_TEXT = {
    "fixed": {
        "mr": "{ref}: काम खरोखर पूर्ण झाले का? कृपया अ‍ॅपमध्ये होय किंवा नाही निवडा. शांततेमुळे तक्रार बंद होत नाही.",
        "hi": "{ref}: क्या काम सच में पूरा हुआ? कृपया ऐप में हाँ या नहीं चुनें। जवाब न देने से शिकायत बंद नहीं होती।",
        "en": "{ref}: Is the problem really fixed? Please tap Yes or No in the app. Silence never closes your case.",
    },
    "missing_detail": {
        "mr": "{ref}: पुढे जाण्यासाठी एका प्रश्नाचे उत्तर हवे आहे. कृपया अ‍ॅपमध्ये उत्तर द्या.",
        "hi": "{ref}: आगे बढ़ने के लिए एक सवाल का जवाब चाहिए। कृपया ऐप में जवाब दें।",
        "en": "{ref}: We need your answer to one question to continue. Please reply in the app.",
    },
    "unfinished_report": {
        "mr": "तुमची अपूर्ण तक्रार जतन आहे. अ‍ॅप उघडून त्याच प्रश्नापासून पुढे जा.",
        "hi": "आपकी अधूरी शिकायत सहेजी गई है। ऐप खोलकर उसी सवाल से आगे बढ़ें।",
        "en": "Your unfinished report is saved. Open the app to continue from the same question.",
    },
}


# In the conversation of the app the question itself stands below this sentence, with its buttons. No word of a case is in it.
CHAT_TEXT = {
    "fixed": {
        "mr": "मी अजून तुमच्या उत्तराची वाट बघतो आहे. तुम्ही सांगितल्याशिवाय ही तक्रार बंद होणार नाही.",
        "hi": "मैं अब भी आपके जवाब का इंतज़ार कर रहा हूँ। आपके बताए बिना यह शिकायत बंद नहीं होगी।",
        "en": "I am still waiting for your answer. This complaint is not closed until you say so.",
    },
    "missing_detail": {
        "mr": "एका प्रश्नाचं उत्तर अजून बाकी आहे.",
        "hi": "एक सवाल का जवाब अभी बाकी है।",
        "en": "One question is still open.",
    },
    "unfinished_report": {
        "mr": "तुमची तक्रार अर्धवट राहिली आहे, ती अजून पाठवलेली नाही. तुम्ही सांगितलेलं सगळं मी जपून ठेवलं आहे. पुढे चालू ठेवायचं का?",
        "hi": "आपकी शिकायत अधूरी है, वह अभी भेजी नहीं गई है। आपने जो बताया वह सब मैंने संभालकर रखा है। क्या आगे बढ़ें?",
        "en": "Your report is not finished, so it has not been sent yet. I kept everything you told me. Shall we go on?",
    },
}
FROM_NOTES = "case_note"  # ``resume_step`` of a wait for the question that an officer put on the case.


def _lang(value: str | None) -> str:
    code = (value or "en").strip().lower()
    return code if code in SAFE_LANGS else "en"


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _is_protected(case: dict[str, Any] | None) -> bool:
    if not case:
        return False
    return bool(is_private(case) or case.get("identity_hiding") or waits_for_supervisor(case))


def _is_urgent(case: dict[str, Any] | None) -> bool:
    if not case:
        return False
    return bool(case.get("priority") == "CRITICAL")


def reminder_text(*, question: str, language: str, target_id: str, protected: bool) -> str:
    """In-app reminder text. Protected cases NEVER include IDs, complaint words, or questions."""
    lang = _lang(language)
    if protected:
        return _PROTECTED_TEXT[lang]
    template = _REMINDER_TEXT.get(question, _REMINDER_TEXT["missing_detail"])[lang]
    return template.format(ref=target_id)


def start_waiting(
    repo: DatabaseRepository,
    *,
    target_id: str,
    question: str,
    grievance_id: str | None = None,
    language: str = "en",
    urgent: bool = False,
    protected: bool = False,
    prompt: str = "",
    resume_step: str | None = None,
    since: datetime | None = None,
) -> dict[str, Any]:
    """Begin (or keep existing active) wait for a citizen reply."""
    if question not in QUESTIONS:
        raise ValueError(f"Unknown question kind: {question}")
    key = f"{target_id}|{question}"
    now_iso = (since or clock.now(repo)).isoformat()
    safe_prompt = "" if protected else (prompt or "")[:240]
    with repo.transaction():
        existing = store.get(repo, WAIT, key)
        turn = int(existing["data"].get("turn") or 1) + 1 if existing else 1  # A second repair is a new question.
        if existing and existing["data"].get("status") in {"waiting", "stopped"} and not existing["data"].get("answered_at"):
            # The same wait goes on: same start, same reminders. What the citizen told since then counts now.
            def refresh(data: dict[str, Any]) -> dict[str, Any]:
                hidden = bool(data["protected"] or protected)  # Privacy is never taken back.
                return {
                    **data, "language": _lang(language), "urgent": bool(urgent), "protected": hidden,
                    "prompt": "" if hidden else safe_prompt or data["prompt"], "resume_step": resume_step or data["resume_step"],
                }

            same = refresh(existing["data"]) == existing["data"]
            return existing["data"] if same else store.change(repo, WAIT, key, refresh)["data"]
        data = {
            "target_id": target_id,
            "grievance_id": grievance_id,
            "question": question,
            "language": _lang(language),
            "since": now_iso,
            "urgent": bool(urgent),
            "protected": bool(protected),
            "prompt": safe_prompt,
            "resume_step": resume_step,
            "reminders_sent": 0,
            "escalated_at": None,
            "answered_at": None,
            "status": "waiting",
            "turn": turn,
        }
        store.put(repo, WAIT, key, data, grievance_id=grievance_id)
        return data


def mark_answered(
    repo: DatabaseRepository,
    target_id: str,
    *,
    question: str | None = None,
    status: str = "answered",
) -> int:
    """End active waits when the citizen replies (or the case leaves the waiting state)."""
    now_iso = clock.now(repo).isoformat()
    closed = 0
    with repo.transaction():
        for rec in store.find(repo, WAIT):
            data = rec["data"]
            if data.get("target_id") != target_id:
                continue
            if question and data.get("question") != question:
                continue
            if data.get("status") != "waiting" and data.get("status") != "stopped":
                continue
            if data.get("answered_at"):
                continue
            # Locked: a reminder at the same moment must not bring the question back.
            store.change(repo, WAIT, rec["key"], lambda now: {**now, "status": status, "answered_at": now_iso})
            closed += 1
    return closed


def stop_waiting(repo: DatabaseRepository, target_id: str, question: str) -> None:
    """The same for one known question, without reading all others: the chat calls it while a person waits."""
    now_iso = clock.now(repo).isoformat()
    try:
        store.change(repo, WAIT, f"{target_id}|{question}", lambda data: (
            data if data.get("answered_at") else {**data, "status": "answered", "answered_at": now_iso}
        ))
    except KeyError:
        pass  # Nobody waited.


def _reminder_key(target_id: str, question: str, number: int, turn: int) -> str:
    return f"{target_id}|{question}|{number}" + (f"|{turn}" if turn > 1 else "")


def open_reminder(repo: DatabaseRepository, target_id: str, question: str) -> str | None:
    """The key of the newest reminder about a question that is still open."""
    row = store.get(repo, WAIT, f"{target_id}|{question}")
    if not row or row["data"].get("answered_at") or not row["data"].get("reminders_sent"):
        return None
    return _reminder_key(target_id, question, int(row["data"]["reminders_sent"]), int(row["data"].get("turn") or 1))


def waiting_for(repo: DatabaseRepository, grievance_id: str) -> dict[str, Any] | None:
    """Shared contract helper: latest active/stopped-waiting state for a grievance, or None."""
    active: list[dict[str, Any]] = []
    for rec in store.find(repo, WAIT, grievance_id=grievance_id):
        data = rec["data"]
        if data.get("status") in {"waiting", "stopped"} and not data.get("answered_at"):
            active.append(data)
    if not active:
        return None
    latest = active[-1]
    return {
        "target_id": latest["target_id"],
        "grievance_id": latest["grievance_id"],
        "question": latest["question"],
        "language": latest["language"],
        "since": latest["since"],
        "urgent": latest["urgent"],
        "protected": latest["protected"],
        "reminders_sent": latest["reminders_sent"],
        "escalated_at": latest["escalated_at"],
        "status": latest["status"],
        "stopped": latest["status"] == "stopped",
        "auto_closed": False,
        "resume_step": latest.get("resume_step"),
        "prompt": "" if latest["protected"] else latest.get("prompt", ""),
    }


def next_step(data: dict[str, Any]) -> dict[str, Any]:
    """What happens by itself if the citizen goes on saying nothing. Never that the case is closed."""
    sent = int(data.get("reminders_sent") or 0)
    left = [(number, hours) for number, hours in SCHEDULE if number > sent]
    if data.get("answered_at") or data.get("status") != "waiting" or not left:
        return {"what": "a_person_decides", "at": None}
    number, hours = left[0]
    tells = number == 1 and (data.get("urgent") or data.get("protected"))
    return {"what": "reminder_and_person" if tells else "reminder", "at": (_parse_dt(data["since"]) + timedelta(hours=hours)).isoformat()}


def reminders_for(repo: DatabaseRepository, target_id: str) -> list[dict[str, Any]]:
    """All reminders issued for a case or unfinished draft, oldest first."""
    return [
        rec["data"]
        for rec in store.find(repo, REMINDER)
        if rec["data"].get("target_id") == target_id
    ]


class DraftError(Exception):
    def __init__(self, says: str, code: int) -> None:
        super().__init__(says)
        self.code = code


def save_unfinished_report(
    repo: DatabaseRepository,
    *,
    draft_id: str,
    owner_id: str,
    language: str,
    resume_step: str,
    prompt: str,
    answers: dict[str, Any],
    urgent: bool = False,
    protected: bool = False,
) -> dict[str, Any]:
    """Persist an unfinished report so the citizen can reopen it at the exact same question."""
    target_id = f"draft:{draft_id}"
    now_iso = clock.now(repo).isoformat()
    record = {
        "draft_id": draft_id,
        "owner_id": owner_id,
        "language": _lang(language),
        "resume_step": resume_step,
        "prompt": prompt[:240],
        "answers": answers,
        "urgent": bool(urgent),
        "protected": bool(protected),
        "saved_at": now_iso,
        "completed_at": None,
    }
    def replace_own(saved: dict[str, Any]) -> dict[str, Any]:
        if saved.get("owner_id") != owner_id:
            raise DraftError("Draft not found.", 404)
        if saved.get("completed_at"):
            raise DraftError("This report was sent already.", 409)
        return record

    with repo.transaction():
        if not store.put_once(repo, DRAFT, draft_id, record):
            store.change(repo, DRAFT, draft_id, replace_own)
        start_waiting(
            repo,
            target_id=target_id,
            question="unfinished_report",
            grievance_id=None,
            language=language,
            urgent=urgent,
            protected=protected,
            prompt=prompt,
            resume_step=resume_step,
        )
    return {
        "draft_id": draft_id,
        "target_id": target_id,
        "language": record["language"],
        "resume_step": resume_step,
        "prompt": record["prompt"],
        "answers": answers,
        "saved_at": now_iso,
        "completed_at": None,
    }


def get_unfinished_report(repo: DatabaseRepository, *, draft_id: str, owner_id: str) -> dict[str, Any] | None:
    """Return an unfinished report only to the citizen who owns it."""
    rec = store.get(repo, DRAFT, draft_id)
    if not rec or rec["data"].get("owner_id") != owner_id:
        return None
    data = rec["data"]
    return {
        "draft_id": data["draft_id"],
        "target_id": f"draft:{draft_id}",
        "language": data["language"],
        "resume_step": data["resume_step"],
        "prompt": data["prompt"],
        "answers": data["answers"],
        "urgent": data["urgent"],
        "protected": data["protected"],
        "saved_at": data["saved_at"],
        "completed_at": data["completed_at"],
        "waiting": bool(not data["completed_at"]),
    }


def complete_unfinished_report(repo: DatabaseRepository, *, draft_id: str, owner_id: str) -> bool:
    """Mark an unfinished draft finished and stop all reminders for it."""
    rec = store.get(repo, DRAFT, draft_id)
    if not rec or rec["data"].get("owner_id") != owner_id:
        return False
    now_iso = clock.now(repo).isoformat()
    with repo.transaction():
        # The report is sent, so its private words are not kept here a second time.
        store.put(repo, DRAFT, draft_id, {**rec["data"], "answers": {}, "prompt": "", "completed_at": now_iso})
        mark_answered(repo, f"draft:{draft_id}", question="unfinished_report")
    return True


def _sync_case_waits(repo: DatabaseRepository, now: datetime) -> None:
    """Recovery safety net: catch cases whose status hook was missed before a restart.

    Everything is read with two questions. Only a case where something is missing costs more, because this runs beside
    the complaints that come in at the same moment."""
    waits = {row["key"]: row for row in store.find(repo, WAIT)}
    open_cases = {case["grievance_id"]: case for case in repo.list_open_grievances({"Closed"})}

    def waiting(gid: str, question: str) -> bool:
        row = waits.get(f"{gid}|{question}")
        return bool(row and row["data"].get("status") in {"waiting", "stopped"} and not row["data"].get("answered_at"))

    for gid, case in open_cases.items():
        if case["status"] in {"Resolved", "Auto-Resolved"}:
            since = _parse_dt(case["resolved_at"]) if case.get("resolved_at") else now
            known = waits.get(f"{gid}|fixed")
            if waiting(gid, "fixed") or known and known["data"].get("answered_at") and since <= _parse_dt(known["data"]["answered_at"]):
                continue
            start_waiting(
                repo,
                target_id=gid,
                question="fixed",
                grievance_id=gid,
                language=case.get("original_language") or "en",
                urgent=_is_urgent(case),
                protected=_is_protected(case),
                since=since,
            )
            continue
        if case["status"] == "Disputed" and waiting(gid, "fixed"):
            mark_answered(repo, gid, question="fixed")
        asked = str((case.get("case_notes") or {}).get("question") or "")
        if asked and not asked.startswith("policy_") and not waiting(gid, "missing_detail"):  # Extension 1 starts and ends the wait for its own questions.
            start_waiting(
                repo,
                target_id=gid,
                question="missing_detail",
                grievance_id=gid,
                language=case.get("original_language") or "en",
                urgent=_is_urgent(case),
                protected=_is_protected(case),
                resume_step=FROM_NOTES,
            )

    # Closed cases should never stay in waiting state.
    for rec in waits.values():
        gid = rec["grievance_id"]
        if not gid or rec["data"].get("answered_at"):
            continue
        case = open_cases.get(gid) or repo.get_grievance(gid)
        if not case or case["status"] == "Closed":
            mark_answered(repo, gid)
        elif rec["data"].get("resume_step") == FROM_NOTES and not (case.get("case_notes") or {}).get("question"):
            stop_waiting(repo, gid, "missing_detail")


def _send_due_reminder(
    repo: DatabaseRepository,
    cfg: Settings,
    rec: dict[str, Any],
    number: int,
    after_hours: int,
    now: datetime,
) -> bool:
    data = rec["data"]
    target_id = data["target_id"]
    question = data["question"]
    gid = rec["grievance_id"]
    turn = int(data.get("turn") or 1)
    key = _reminder_key(target_id, question, number, turn)
    protected = bool(data.get("protected")) or _is_protected(repo.get_grievance(gid) if gid else None)
    urgent = bool(data.get("urgent"))
    text = reminder_text(question=question, language=data["language"], target_id=target_id, protected=protected)
    payload = {
        "target_id": target_id,
        "grievance_id": gid,
        "question": question,
        "number": number,
        "after_hours": after_hours,
        "sent_at": now.isoformat(),
        "channel": "in_app",
        "language": data["language"],
        "protected": protected,
        "text": text,
    }
    with repo.transaction():
        # Read again and locked: the answer can have arrived a moment ago.
        data = store.change(repo, WAIT, rec["key"], lambda now: now)["data"]
        if data.get("answered_at") or int(data.get("turn") or 1) != turn:
            return False
        if not store.put_once(repo, REMINDER, key, payload, grievance_id=gid):
            return False
        new_status = "stopped" if number >= SCHEDULE[-1][0] else "waiting"
        store.put(
            repo,
            WAIT,
            rec["key"],
            {
                **data,
                "reminders_sent": max(int(data.get("reminders_sent") or 0), number),
                "status": new_status,
            },
            grievance_id=gid,
        )
        if gid:
            repo.create_notification(
                grievance_id=gid,
                channel="PUSH",
                recipient_masked="protected-in-app" if protected else "in the app",
                message_body=text,
                status="WITHHELD_SAFETY_LOCK" if protected else "IN_APP",
                dedupe_key=f"silence:{key}",
            )
            record_audit_events(
                repo,
                gid,
                [
                    ai_log.line(
                        ai_log.DEADLINE,
                        "SILENCE_REMINDER_SENT",
                        (
                            f"In-app reminder {number} prepared after {after_hours} hours without a reply. "
                            "Case remains open; silence never counts as fixed."
                        ),
                        model=ai_log.RULES,
                        rule="SILENCE_NEVER_CLOSES",
                        reminder_number=number,
                        channel="in_app",
                        protected=protected,
                    )
                ],
            )
            repo.after_commit(
                lambda: get_event_bus().publish(
                    "supervisor_alert",
                    {
                        "grievance_id": gid,
                        "level": "ESCALATED" if (urgent or protected) else "REMINDER",
                        "message": f"{gid} is still waiting for the citizen (reminder {number}).",
                    },
                )
            )
    return True


def _ask_a_person(repo: DatabaseRepository, rec: dict[str, Any], now: datetime) -> None:
    """An urgent or protected wait without an answer after the first reminder, also when it became urgent only later."""
    if rec["data"].get("escalated_at") or not rec["data"].get("reminders_sent"):
        return
    key = rec["key"]
    with repo.transaction():
        rec = store.get(repo, WAIT, key)
        data, gid = rec["data"], rec["grievance_id"]
        case = repo.get_grievance(gid) if gid else None
        if data.get("answered_at") or data.get("escalated_at") or not data.get("reminders_sent"):
            return
        if not (data.get("urgent") or data.get("protected") or _is_protected(case)) or gid and (not case or case["status"] == "Closed"):
            return
        if case:
            escalation.needs_person(
                repo,
                case,
                trigger_key=f"{gid}|silence|{data['question']}|{int(data.get('turn') or 1)}",
                reason=(
                    "Protected or urgent case had no citizen reply after 24 hours. "
                    "Silence never closes a case; a person should follow up."
                ),
            )
        store.change(repo, WAIT, key, lambda data: {**data, "escalated_at": now.isoformat()})


def run_silence_check(repo: DatabaseRepository, cfg: Settings, now: datetime | None = None) -> dict[str, Any]:
    """Process due 24h and 72h in-app reminders without ever closing any case."""
    current = now or clock.now(repo)
    _sync_case_waits(repo, current)
    sent: list[str] = []
    for rec in store.find(repo, WAIT):
        data = rec["data"]
        if data.get("answered_at"):
            continue
        if data.get("status") != "waiting":
            _ask_a_person(repo, rec, current)
            continue
        elapsed_hours = (current - _parse_dt(data["since"])).total_seconds() / 3600
        for number, threshold_hours in SCHEDULE:
            if elapsed_hours >= threshold_hours and number > int(rec["data"].get("reminders_sent") or 0):
                if _send_due_reminder(repo, cfg, rec, number, threshold_hours, current):
                    sent.append(f"{data['target_id']}|{data['question']}|{number}")
                    # Refresh snapshot so reminder 2 sees updated reminders_sent / escalated_at.
                    refreshed = store.get(repo, WAIT, rec["key"])
                    if refreshed:
                        rec = refreshed
        _ask_a_person(repo, rec, current)
    return {"reminders_sent": sent}


@on("status_changed")
def _on_status_changed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any], before: str) -> None:
    gid = case["grievance_id"]
    if case["status"] == "Closed":
        mark_answered(repo, gid)
    elif case["status"] in {"Resolved", "Auto-Resolved"}:
        mark_answered(repo, gid, question="missing_detail", status="not_needed")
        start_waiting(
            repo,
            target_id=gid,
            question="fixed",
            grievance_id=gid,
            language=case.get("original_language") or "en",
            urgent=_is_urgent(case),
            protected=_is_protected(case),
            since=clock.now(repo),
        )
    elif case["status"] in {"Closed", "Disputed"} or before in {"Resolved", "Auto-Resolved"}:
        mark_answered(repo, gid, question="fixed")


@on("disputed")
def _on_disputed(repo: DatabaseRepository, cfg: Settings, case: dict[str, Any]) -> None:
    mark_answered(repo, case["grievance_id"])


@on("sweep")
def _on_sweep(repo: DatabaseRepository, cfg: Settings, now: datetime) -> None:
    run_silence_check(repo, cfg, now)
