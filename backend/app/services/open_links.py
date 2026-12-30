"""Links that open another program with everything filled in: Google Maps, Gmail and WhatsApp.

Nothing is sent from here. The officer presses "Send" in the other program, and we never see whether they did.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any
from urllib.parse import quote, urlencode

from app.config import Settings
from app.db import DatabaseRepository
from app.security import mask_contact, scrub_pii
from app.services import case_brief, chat_words
from app.services.district import DISTRICT
from app.services.geo_service import NO_PLACE_NEEDED, PLACE_NOT_TOLD, PLACE_ON_MAP
from app.services.holds import is_private
from app.services.local_names import department_name, service_name
from app.services.stages import due_of, is_late, stage_of

_ADDRESS = re.compile(r"[^\s@,;:<>\"']+@[^\s@,;:<>\"']+\.[^\s@,;:<>\"']+")


def _hidden(case: dict[str, Any]) -> bool:
    return bool(is_private(case) or case["identity_hiding"])


# ------------------------------------------------------------------ Google Maps
def map_link(case: dict[str, Any]) -> str | None:
    """https://developers.google.com/maps/documentation/urls/get-started needs no key. Never for a hidden or private case."""
    place = str(case["broad_location_locality"])
    if _hidden(case) or place == NO_PLACE_NEEDED:
        return None
    if case["location_precision"] == "EXACT_CIVIC" and case.get("geo_lat") is not None:
        where = f"{float(case['geo_lat']):g},{float(case['geo_lng']):g}"
    elif place in (PLACE_NOT_TOLD, PLACE_ON_MAP):
        return None
    else:
        where = f"{place}, {case['broad_location_taluka']}, {DISTRICT.english_name} district, {DISTRICT.state}"
    return f"https://www.google.com/maps/search/?api=1&query={quote(where)}"


# ------------------------------------------------------------------ Gmail, to a department
def one_address(text: str) -> bool:
    return bool(_ADDRESS.fullmatch(text)) and len(text) <= 200


def _case_page(settings: Settings, case: dict[str, Any]) -> str:
    return f"{settings.dashboard_url.rstrip('/')}/#/case/{case['grievance_id']}"


def _work_facts(case: dict[str, Any], category: dict[str, Any], department: dict[str, Any]) -> list[str]:
    brief = case_brief.of(case, category)
    said = scrub_pii(str(brief["what"]))
    return [
        f"Department: {department['department_name']}",
        f"Complaint number: {case['grievance_id']}",
        f"Problem: {category['subcategory']}" + (f". {said}" if said != category["subcategory"] else ""),
        f"Place: {case_brief.where(case)}",
        f"Priority: {case['priority']}",
        f"Time limit: {case_brief.due_day(case)}",
    ]


def email_text(
    settings: Settings, case: dict[str, Any], category: dict[str, Any], department: dict[str, Any], kind: str,
    *, now: datetime,
) -> tuple[str, str]:
    """Subject and text for the department. Never the citizen's name or number; a private case gives only its number."""
    gid, page = case["grievance_id"], _case_page(settings, case)
    if is_private(case):
        return f"Complaint {gid}", f"Please open the dashboard to read complaint {gid}.\n\n{page}"
    brief = case_brief.of(case, category)
    due, facts = case_brief.due_day(case), _work_facts(case, category, department)
    if kind == "reminder":
        subject = f"Reminder {gid}: the time limit {'ended' if is_late(case, now) else 'ends'} on {due}"
        ask = ["Please tell us today what is done and what is still open."]
    elif kind == "question":
        subject = f"Question about {gid}: {category['subcategory']}"
        missing = " and ".join(brief["missing"])
        ask = [f"We do not know {missing} yet. Can your staff find it out?" if missing else "Our question: "]
    else:
        subject = f"Work order {gid}: {category['subcategory']}"
        ask = [f"First step: {scrub_pii(str(brief['first_step']))}", "", "Please answer with what was done, and add a photo."]
    return subject, "\n".join([*facts, "", *ask, "", f"The whole case: {page}"])


def gmail_link(to: str, subject: str, text: str) -> str:
    fields = {"view": "cm", "fs": "1", "to": to, "su": subject, "body": text}
    return f"https://mail.google.com/mail/?{urlencode(fields, quote_via=quote)}"


# ------------------------------------------------------------------ WhatsApp, to the citizen
def contact_of(repo: DatabaseRepository, case: dict[str, Any], vault: dict[str, Any] | None) -> dict[str, Any]:
    """The number, only masked. ``checked``: the person proved with a code by SMS that it is theirs."""
    vault = {} if vault is None or _hidden(case) else vault
    phone = vault.get("phone")
    checked = bool(phone and vault.get("auth_user_id") and repo.has_citizen_account(str(vault["auth_user_id"])))
    either = phone or vault.get("contact_phone")
    return {"masked_phone": mask_contact(either) if either else None, "checked": checked, "whatsapp": checked}


def in_words(case: dict[str, Any]) -> str:
    """The language that the citizen chose in the app. Marathi when it is not known."""
    return case["original_language"] if case["original_language"] in ("mr", "hi", "en") else "mr"


def update_sentence(case: dict[str, Any], category: dict[str, Any], language: str, *, now: datetime) -> str:
    """One fixed sentence about how far the case is. The chat says the same one."""
    if case["ai_auto_closed"]:
        return chat_words.pick("status_answered", language, [])
    stage = stage_of(case)
    kind = "late" if is_late(case, now) and stage in ("received", "working") else stage
    return chat_words.pick(
        f"status_{kind}", language, [], service=service_name(category, language), date=chat_words.day(due_of(case), language)
    )


def update_text(settings: Settings, case: dict[str, Any], category: dict[str, Any], department: dict[str, Any], *, now: datetime) -> str:
    """The whole update for a phone, in fixed words and the language of the case."""
    language = in_words(case)
    return chat_words.pick(
        "whatsapp", language, [],
        id=case["grievance_id"],
        state=chat_words.book()["stages"][stage_of(case)][language],
        department=department_name(department, language),
        news=update_sentence(case, category, language, now=now),
        link=settings.citizen_app_url,
    )


def whatsapp_link(
    settings: Settings, case: dict[str, Any], category: dict[str, Any], department: dict[str, Any], phone: str,
    *, now: datetime,
) -> str:
    """https://faq.whatsapp.com/5913398998672934: the number without plus or zeros, and the text."""
    text = update_text(settings, case, category, department, now=now)
    return f"https://wa.me/{re.sub(r'[^0-9]', '', phone)}?text={quote(text)}"
