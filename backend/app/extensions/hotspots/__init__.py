"""Recurrence needs a repair between incidents. Never infer repairs from silence."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re

from app.extensions import clock, store
from app.extensions.escalation import hides_words
from app.services.incident_service import compare_places, same_incident
from app.services.geo_service import PLACE_NOT_TOLD, PLACE_ON_MAP


def _instant(value):
    if not value:
        return None
    stamp = datetime.fromisoformat(str(value))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _a_year_before(now):
    try:
        return now.replace(year=now.year-1)
    except ValueError:  # 29 February
        return now.replace(year=now.year-1, day=28)


def _reports(rows, now, start):
    unique = {r["grievance_id"]: r for r in rows}
    for row in unique.values():
        if hides_words(row):
            continue
        at = _instant(row.get("created_at") or row.get("submission_date"))
        place = (row.get("broad_location_locality") or "").strip()
        if not at or not start <= at <= now or place in {"", PLACE_NOT_TOLD}:
            continue
        if place == PLACE_ON_MAP and (row.get("location_precision") != "EXACT_CIVIC"
                                     or row.get("geo_lat") is None or row.get("geo_lng") is None):
            continue
        fixed = None
        if row.get("status") in {"Resolved", "Closed"} and not row.get("ai_auto_closed"):
            fixed = _instant(row.get("resolved_at") or row.get("resolution_date"))
            if fixed and not at <= fixed <= now:
                fixed = None
        yield dict(row, at=at, fixed=fixed, place=place, raw_complaint_text=(
            row.get("raw_complaint_text") or row.get("complaint_text") or ""))


_ASSET = re.compile(r"(pole|hand\s?pump|borewell|valve|transformer|खांब|हातपंप|खंभा|हैंडपंप)\s*(?:no\.?|number|क्र\.?|नंबर)?\s*[-#]?\s*([0-9०-९]+)", re.IGNORECASE)


def _assets(row):
    return {(re.sub(r"\s", "", kind.lower()), int(number)) for kind, number in _ASSET.findall(row["raw_complaint_text"] + " " + row["place"])}


def _same_place(a, b):
    if a.get("broad_location_taluka") != b.get("broad_location_taluka"):
        return False
    known, other = _assets(a), _assets(b)
    if {k for k, _ in known} & {k for k, _ in other} and not known & other:
        return False  # Pole 12 and pole 47 are two things, however near they stand.
    match = compare_places(a, b)
    if PLACE_ON_MAP in (a["place"], b["place"]):
        return match.strong and match.value == "same"
    if match.value == "different":
        return False
    return match.value == "same" or a["place"].casefold() == b["place"].casefold()


def _incidents(group):
    incidents = []
    for row in group:
        if not incidents:
            incidents.append([row])
            continue
        previous = incidents[-1]
        repaired = max((r["fixed"] for r in previous if r["fixed"]), default=None)
        if repaired and row["at"] > repaired:
            incidents.append([row])
        elif row["at"] - previous[0]["at"] <= timedelta(days=7):
            anchor = previous[0]
            equal = row["place"].casefold() == anchor["place"].casefold() and _same_place(row, anchor)
            # The office may change under a new policy. The broken thing stays the same one.
            if equal or same_incident({**row, "department_id": anchor["department_id"]}, anchor, threshold=.85):
                previous.append(row)
        elif not repaired and row["fixed"]:
            # Keep the documented repair as the anchor, without counting a recurrence.
            incidents[-1] = [row]
    return incidents


def _cite(row):
    return dict(id=row["grievance_id"], department_id=row["department_id"], date=row["at"].date().isoformat(), place=row["place"],
                repaired=row["fixed"].date().isoformat() if row["fixed"] else None)


def _rhythm(events, strong):
    """How long each repair lasted, and what that means for the next one. An estimate for an inspection, never a promise."""
    mended = [max((r["fixed"] for r in event if r["fixed"]), default=None) for event in events]
    held = [(event[0]["at"] - fixed).days for fixed, event in zip(mended, events[1:]) if fixed]
    trend = None
    if len(held) > 1:
        trend = "shorter" if held[-1] <= .8 * held[0] else "longer" if held[-1] >= 1.25 * held[0] else "steady"
    # A repair that is still good: the last one held this long, and a little less each time when they get shorter.
    fade = min(1, max(.4, held[-1] / held[-2])) if trend == "shorter" and held[-2] else 1
    again = mended[-1] + timedelta(days=round(held[-1] * fade)) if held and mended[-1] else None
    urgency = min(100, 15 * len(events) + 3 * sum(map(len, events)) + 20 * (trend == "shorter") + 15 * strong + 10 * (not mended[-1]))
    return dict(repair_held_days=held, trend=trend, again_by=again.date().isoformat() if again else None,
                open_now=not mended[-1], urgency=urgency)


def _same_things(rows, now, start):
    """The reports, and the same reports in groups: one type of damage at one place, whichever office had it."""
    reports = sorted(_reports(rows, now, start), key=lambda r: (r["at"], r["grievance_id"]))
    groups = defaultdict(list)
    for row in reports:
        bucket = groups[row["category_id"], row.get("broad_location_taluka")]
        for group in bucket:
            if _same_place(row, group[0]):
                group.append(row)
                break
        else:
            bucket.append([row])
    return reports, [group for bucket in groups.values() for group in bucket]


def analyse(rows, now):
    reports, groups = _same_things(rows, now, _a_year_before(now))
    findings = []
    for group in groups:
        events = _incidents(group)
        if len(events) >= 2:
            counted = {r["grievance_id"] for event in events for r in event}
            unclear = [r for r in group if r["grievance_id"] not in counted]
            first, last = events[0][0], events[-1][0]
            category = first["category_id"]
            links = {"C003": {"C001", "C002"}, "C001": {"C003"}, "C002": {"C003"}}
            related = [_cite(r) for r in reports if r["category_id"] in links.get(category, ())
                       and _same_place(first, r)]
            source = "|".join([first.get("broad_location_taluka") or "", first["place"].casefold(),
                               category, last["grievance_id"]])
            strong = all(compare_places(first, event[0]).strong for event in events[1:])
            cause = ("A leaking pipe may be damaging the road." if related else
                     "A damaged pipe may be leaking again." if category == "C003" else
                     "The earlier repair may not have addressed the underlying problem.")
            findings.append(dict(
                key=sha256(source.encode()).hexdigest(), category_id=category, place=first["place"],
                taluka=first.get("broad_location_taluka"), incident_count=len(events),
                report_count=len(group), incidents=[list(map(_cite, event)) for event in events],
                # Told while the damage was still open. They may be about the same damage or another one, so they start no new incident.
                unclear=list(map(_cite, unclear)),
                related=related, cause=cause,
                departments=list(dict.fromkeys(r["department_id"] for r in group)),
                against="The reports may concern different assets. A recorded repair can be incomplete.",
                strength=("strong" if len(events) >= 3 else "medium") if strong else "low",
                proposal="Preventive inspection", **_rhythm(events, strong)))
    return sorted(findings, key=lambda finding: -finding["urgency"])


def past_cases(repo):
    """They never change, so 800 of them need not travel from the database for every look at the map."""
    def load():
        return repo.list_historical_grievances(limit=800)

    return load() if repo._pool is None else repo.remembered("old_cases", load, 600)


def findings(repo):
    live = repo.list_grievances(limit=None)
    result = analyse([*past_cases(repo), *live], clock.now(repo))
    mine, work = {row["grievance_id"] for row in live}, inspections.all_of(repo)
    decided = {row["key"]: row["data"] for row in store.find(repo, "inspection")}
    for item in result:
        item["decision"] = decided.get(item["key"])
        cited = {row["id"] for event in item["incidents"] for row in event}
        item["live"] = bool(cited & mine)  # The past cases are made up: nobody is sent out for them alone.
        item["inspection"], item["unclear_inspections"] = inspections.matching(work, item, cited)
        if item["inspection"] and not item["decision"]:
            item["decision"] = item["inspection"]["decision"]  # A new report changed the key. The agreed inspection goes on.
    return result


WINDOWS = (30, 60, 90)


def lasting(rows, now, live):
    """Did the repair last? Every repaired damage counts, not only those that came back, so the share is honest.

    ``live``: the numbers of the real cases. A real repair counts when the citizen confirmed it, and only then is it Closed."""
    rows = list({r["grievance_id"]: r for r in rows}.values())
    _, groups = _same_things(rows, now, datetime.min.replace(tzinfo=timezone.utc))
    kinds = {"confirmed": [], "unconfirmed": [], "practice": []}
    for group in groups:
        events = _incidents(group)
        for event, after in zip(events, [*events[1:], None]):
            repaired = [r for r in event if r["fixed"]]
            if not repaired:
                continue
            last = max(repaired, key=lambda r: (r["fixed"], r["grievance_id"]))
            kind = "practice" if last["grievance_id"] not in live else "confirmed" if last["status"] == "Closed" else "unconfirmed"
            back = after[0]["at"] if after else None
            kinds[kind].append(dict(
                category_id=last["category_id"], place=event[0]["place"], taluka=last.get("broad_location_taluka"),
                repaired=last["fixed"].isoformat(), came_back=back.isoformat() if back else None,
                days=(back - last["fixed"]).total_seconds() / 86400 if back else None, age=(now - last["fixed"]).total_seconds() / 86400,
                reports=[_cite(r) for r in event], next_reports=[_cite(r) for r in after or []]))

    def windows(repairs):
        out = []
        for days in WINDOWS:
            watched = [r for r in repairs if r["age"] >= days]
            out.append(dict(days=days, came_back=sum(r["days"] is not None and r["days"] <= days for r in watched),
                            repairs=len(watched), too_early=len(repairs) - len(watched)))
        return out

    return dict(
        as_of=now.isoformat(), private_left_out=sum(hides_words(r) for r in rows),
        **{kind: dict(windows=windows(repairs), repairs=sorted(repairs, key=lambda r: (r["days"] is None, r["days"] or 0, r["repaired"])))
           for kind, repairs in kinds.items()})


from app.extensions.hotspots import inspections  # noqa: E402  It needs nothing from here.
