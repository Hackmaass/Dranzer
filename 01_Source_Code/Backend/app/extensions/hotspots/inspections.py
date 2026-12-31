"""An agreed inspection is real work: one owner, one due date, and a supervisor who checks it.

It has its own number. The key of a finding changes with every new report, and the number does not, so a third report while
the work is open joins the same inspection. The old complaints stay closed.
"""
from datetime import datetime, timedelta

from fastapi import HTTPException

from app.extensions import clock, store
from app.security import scrub_pii
from app.services import chat_words
from app.services.local_names import service_name, taluka_name
from app.services.roles import FIELD_WORKER

KIND = "inspection_work"
OPEN = {"assigned", "started", "submitted", "returned"}
# Which states a step may start from. The same step twice changes nothing.
STEPS = {"started": {"assigned", "returned"}, "submitted": {"assigned", "started", "returned"},
         "verified": {"submitted"}, "returned": {"submitted"}}


def all_of(repo):
    return [row["data"] for row in store.find(repo, KIND)]


def matching(works, finding, cited):
    """The inspection of this finding, and how many could be meant when it is not clear. Shared reports decide, never a name."""
    own = [w for w in works if w["key"] == finding["key"]]
    if own:
        return own[0], 0
    open_ones = [w for w in works if w["state"] in OPEN and w["category_id"] == finding["category_id"]
                 and w["taluka"] == finding["taluka"] and cited & set(w["cited"])]
    return (open_ones[0], 0) if len(open_ones) == 1 else (None, len(open_ones))


def give(repo, finding, decision, officer_id, days, by):
    if finding["inspection"]:
        return finding["inspection"]  # Pressed twice, or a new report joined an inspection that goes on.
    if finding["unclear_inspections"]:
        raise HTTPException(409, "More than one open inspection could be meant. Finish one of them first.")
    if not finding["live"]:
        raise HTTPException(409, "These are only made-up past cases, so nobody is sent out.")
    worker = repo.get_officer(officer_id=officer_id)
    if not worker or not worker["active"] or worker["role"] != FIELD_WORKER:
        raise HTTPException(422, "Choose a field worker.")
    now = clock.now(repo)
    number = f"INS-{finding['key'][:8].upper()}"
    store.put_once(repo, KIND, number, dict(
        number=number, key=finding["key"], category_id=finding["category_id"], place=finding["place"], taluka=finding["taluka"],
        cited=sorted({row["id"] for event in finding["incidents"] for row in event}),
        finding={name: finding[name] for name in ("incidents", "incident_count", "report_count", "strength", "cause", "departments")},
        decision=decision, state="assigned", officer_id=str(worker["officer_id"]), name=worker["full_name"],
        instruction=scrub_pii(decision["reason"]), due_at=(now + timedelta(days=days)).isoformat(),
        history=[dict(at=now.isoformat(), state="assigned", by=by.signature, note="")]))
    return store.get(repo, KIND, number)["data"]  # Of two at the same time, the first one counts.


def move(repo, number, state, note, by):
    def edit(work):
        worker_step = state in ("started", "submitted")
        if worker_step and work["officer_id"] != by.user_id:
            raise HTTPException(404, "There is no such inspection.")
        if not worker_step and work["officer_id"] == by.user_id:
            raise HTTPException(403, "Nobody checks their own work.")
        if work["state"] == state:
            return work
        if work["state"] not in STEPS[state]:
            raise HTTPException(409, "The inspection has changed. Look at it again.")
        step = dict(at=clock.now(repo).isoformat(), state=state, by=by.signature, note=note)
        return {**work, "state": state, "history": [*work["history"], step]}

    try:
        return store.change(repo, KIND, number, edit)["data"]
    except KeyError:
        raise HTTPException(404, "There is no such inspection.") from None


def shown(work, now):
    return {**work, "late": work["state"] in OPEN and datetime.fromisoformat(work["due_at"]) <= now}


def for_worker(repo, work, language, now):
    """What, where and until when. Never a complaint number or a word of a citizen."""
    due, last = datetime.fromisoformat(work["due_at"]), work["history"][-1]
    return dict(
        number=work["number"], state=work["state"], place=work["place"], taluka=taluka_name(work["taluka"], language),
        service=service_name(repo.get_category(work["category_id"]) or {"subcategory": work["category_id"]}, language),
        due=chat_words.day(due, language), late=shown(work, now)["late"], times=work["finding"]["incident_count"],
        instruction=work["instruction"], returned=last["note"] if work["state"] == "returned" else "")
