# Harness: Astra

**Starter prompt:** Read `docs/extensions/CONTRACT.md` and `docs/extensions/HARNESS_ASTRA.md`. Work on branch `ext/astra`, made
from `origin/extensions`. Run prompts A0 to A3 in order without waiting for me. After each one: run the tests, commit, tick
`docs/extensions/progress/astra.md`, push `ext/astra` and open a pull request into `extensions`. If ticks exist, continue at
the first open one. Edit only the files of your lane. Never touch `main`, `continuationmain`, `admin-web` or `citizen-app`.

## A0. Extension 4, server (to 1:15). Start with the pure functions, before the foundation is ready
`evidence/`: `review()` as in the contract. First read `services/photo_proof.py`: it already finds reused, resized, darker and
mirrored photos. Call it, do not change it. Add with Pillow only:
- cropped copies (compare many windows of the old photo at several sizes), and the same photo used as before and after;
- distance to the case, and a photo time before the filing date, **only when known**. We remove this data when saving; ask
  Opus for private time and place fields. Until then take them as parameters.
- Missing time, missing place, blurred or dark means `more_evidence`, never "cheating".
- Optional AI sentence on what changed. It never raises the verdict. A person always decides on `needs_review`.
- The result is saved per case and pair of photos, with the officer's decision and reason.
**Test:** draw your own sample pictures in code. Copies, crops at 60%, 75% and 90%, and at least 10 different pictures of similar
roads. Measure how often it is wrong and write it down.

## A1. Extension 4, demo (to 1:40)
`GET /api/extensions/evidence/{case}` and `POST .../decision` for officers. Two ready pairs for the demo: a plausible repair and a
cropped or reused photo, each with matched, suspicious and uncertain sentences.

## A2. Extension 6 (to 2:45)
`hotspots/`: use the 800 past cases and the live ones. Reuse `same_incident` and `compare_places`.
- First group reports of one incident: same place and problem, close in time, before the repair. Then look for
  **separate** incidents that return after a repair, in the last 12 months.
- Link related problems, for example leak and road damage in one place.
- Each finding: case IDs, dates, place, number of incidents and reports, possible cause as "may", what speaks against it, and low,
  medium or strong evidence. Never "proven". Protected cases are never used or shown.
- Proposal "preventive inspection": an officer accepts or refuses with a reason; key per place, type and last incident.
- No finding may count one incident twice. The past data is made up: say so.
**Demo check:** five reports of one leak in a week give no hotspot; three leaks months apart, each repaired, give one.

## A3. Break it (to 3:30)
After Opus merges you: attack extensions 2, 3, 5 and 7 with tests in `01_Source_Code/Other_Files/tests/extensions/test_attack.py`: the same dispute
twice at once, a restart in the middle, clock jumps, transfers in a circle of three, a late dispute, an officer without the right.
Report faults under "Asks" with steps to repeat.
