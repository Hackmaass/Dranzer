"""Recurrence needs a repair between incidents. Never infer repairs from silence."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from app.extensions import clock, store
from app.extensions.escalation import hides_words
from app.services.incident_service import compare_places, same_incident
from app.services.geo_service import PLACE_NOT_TOLD, PLACE_ON_MAP


def _instant(value):
    if not value:
        return None
    stamp = datetime.fromisoformat(str(value))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def _reports(rows, now):
    try:
        start = now.replace(year=now.year-1)
    except ValueError:  # 29 February
        start = now.replace(year=now.year-1, day=28)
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


def _same_place(a, b):
    if a.get("broad_location_taluka") != b.get("broad_location_taluka"):
        return False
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
            if same_incident(row, anchor, threshold=.85) or equal:
                previous.append(row)
        elif not repaired and row["fixed"]:
            # Keep the documented repair as the anchor, without counting a recurrence.
            incidents[-1] = [row]
    return incidents


def _cite(row):
    return dict(id=row["grievance_id"], date=row["at"].date().isoformat(), place=row["place"],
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


def analyse(rows, now):
    reports = sorted(_reports(rows, now), key=lambda r: (r["at"], r["grievance_id"]))
    groups = defaultdict(list)
    for row in reports:
        bucket = groups[row["category_id"], row["department_id"], row.get("broad_location_taluka")]
        for group in bucket:
            if _same_place(row, group[0]):
                group.append(row)
                break
        else:
            bucket.append([row])

    findings = []
    for bucket in groups.values():
        for group in bucket:
            events = _incidents(group)
            if len(events) < 2:
                continue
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
                report_count=sum(map(len, events)), incidents=[list(map(_cite, event)) for event in events],
                related=related, cause=cause,
                against="The reports may concern different assets. A recorded repair can be incomplete.",
                strength=("strong" if len(events) >= 3 else "medium") if strong else "low",
                proposal="Preventive inspection", **_rhythm(events, strong)))
    return sorted(findings, key=lambda finding: -finding["urgency"])


def findings(repo):
    def load():
        return repo.list_historical_grievances(limit=800)

    # The past cases never change, so 800 of them need not travel from the database for every look at the map.
    history = load() if repo._pool is None else repo.remembered("old_cases", load, 600)
    result = analyse([*history, *repo.list_grievances(limit=None)], clock.now(repo))
    decided = {row["key"]: row["data"] for row in store.find(repo, "inspection")}
    for item in result:
        item["decision"] = decided.get(item["key"])
    return result
