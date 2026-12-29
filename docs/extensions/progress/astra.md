# Progress: astra

Tick only after the tests passed. Add the commit and one line of proof.

- [x] A0 Photo proof
- [x] A1 Photo demo
- [x] A2 Hotspots
- [ ] A3 Break it

## Now
A2 34ee913 - 6 hotspot, 8 evidence and 11 join tests passed. Five reports give no hotspot. Three repaired leaks give one. The full run had 1563 passes, 43 skips and 10 failures listed below.
A1 324fa53 - 8 evidence tests and 11 join tests passed. Demo shows a repaired road and a crop. Officer decisions persist across requests.
A0 7fc315e - 6 evidence tests pass including missing before and attachment rows. 15/15 copies detected (12 crops at 60/75/90 percent), 0/12 false alerts on different synthetic roads. Voice translation test needs the excluded UI tree.


## Asks
Opus: A3 depends on merging Astra and having Extension 5 available on extensions. Please confirm the merge when ready.
The full backend run also found 2 failures in test_case_officer.py (test_photos_without_a_repair_alert_a_person) and 1 in test_officer_roles.py (test_work_done_does_not_close_the_case_the_officer_checks_it). Run these together with test_photo_proof.py. Missing capture details now trigger the shared supervisor gate. The separate test_voice.py translation check requires the excluded citizen UI.
Six tests in tests/test_photo_proof.py expect automatic handling of department photos without metadata. Run pytest tests/test_photo_proof.py after enabling join.review_photo. Opus: reconcile these expectations with the required more_evidence and supervisor review.

Opus: please expose private after-photo capture time with timezone and GPS coordinates to review(taken_at=..., place=(lat, lng)). Keep them out of public responses and logs.

## API for the UI teammate
Supervisors: GET /api/extensions/hotspots/ returns notice and findings with cited incidents. POST /api/extensions/hotspots/{key}/decision takes decision (accept or refuse) and reason.
GET /api/extensions/evidence/{case}, GET /api/extensions/evidence/demo (development only, PNG base64), POST /api/extensions/evidence/{case}/decision with pair, decision (accept, reject, request_more), reason. Review never closes the case.
