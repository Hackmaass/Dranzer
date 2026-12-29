# Progress: astra

Tick only after the tests passed. Add the commit and one line of proof.

- [x] A0 Photo proof
- [ ] A1 Photo demo
- [ ] A2 Hotspots
- [ ] A3 Break it

## Now
A0 7fc315e - 6 evidence tests pass including missing before and attachment rows. 15/15 copies detected (12 crops at 60/75/90 percent), 0/12 false alerts on different synthetic roads. Voice translation test needs the excluded UI tree.


## Asks
Six tests in tests/test_photo_proof.py expect automatic handling of department photos without metadata. Run pytest tests/test_photo_proof.py after enabling join.review_photo. Opus: reconcile these expectations with the required more_evidence and supervisor review.

Opus: please expose private after-photo capture time with timezone and GPS coordinates to review(taken_at=..., place=(lat, lng)). Keep them out of public responses and logs.

## API for the UI teammate
Nothing yet.

