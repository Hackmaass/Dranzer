# Claude master prompt · citizen app and officer dashboard

You own the two Takrarsathi clients. Work in `work/claude-clients` from `origin/feat/nivaran-organizer-first`. Read `docs/organizer/CONTRACT.md` first. Check git status, read the problem and inspect the actual app, API schemas and existing tests before editing. Follow only your ownership paths in the contract. Keep AWS untouched. Work on code now.

Treat the packets below as a harness. For each packet write a short executable task prompt in `docs/organizer/claude/<packet>.md` with the objective, observed starting behavior, exact files, user flow, cases to test, commands and definition of done. Then execute that packet yourself. Prove behavior with a test or a recorded manual observation. Fix failures before moving on. Maintain `docs/organizer/claude/STATUS.md` with evidence and unresolved API requests. If blocked, label it and continue independent work. Resume at the first unverified item on a subsequent run. Do not claim to run another agent or to deliver an untested feature.

## C1 · Confirmation and truth about progress

Inspect `frontend/citizen-app/src/api/client.ts`, `screens/ChatIntakeScreen.tsx`, `MyTicketsScreen.tsx`, `TicketDetailScreen.tsx`, `context/CitizenAuthContext.tsx` and `i18n/translations.ts`. Implement the shared contract with strict response types, cancellable timeouts, empty location prompts and a draft invalidated by edits. Preserve the original words as editable input. Distinguish an ambiguous complaint from a missing department. Never choose category zero by default. Clearly show department, reason, urgency, missing details, deadline and review state. File once on explicit confirmation. Preserve content after errors. Keep contact, GPS and secrets out of persisted client logs.

Prove four journeys with the backend. A pothole repair stays open. An exact directory question can close after separate answer acceptance. A misleading park label with a stalking report goes to restricted review. An unknown taluka stays unconfirmed. Confirm or dispute a real resolution and reload to show the same ID reopened. No fake progress percentage. Show the last verified action, next responsible role and time remaining.

## C2 · Speech usable in Marathi, Hindi and English

Inspect `VoiceRecorder.tsx`, `TtsPlayButton.tsx`, recorder permissions and API methods. Implement `/api/media/transcribe` and the read-back contract. Offer local keyboard dictation first when supported. Never send private audio to a network fallback. For a consented synthetic recording, show a 25-second timer, stop and cancel, preserve the real MIME, discard stale async results and present an editable transcript before draft generation. Avoid duplicate capture on Android. Release microphone, media streams, audio player and object URLs on cancellation and unmount.

Use `expo-speech` at a compatible Expo SDK version for Android read-back, browser speech synthesis on web, query available voices, match mr-IN, hi-IN and en-IN and speak the displayed localized message. Missing voice means a clear visual fallback and install-language guidance. Stop playback on navigation and avoid automatic reading of private data. Test denied microphone, silence, a noisy clip, code-switching, missing language pack, timeout, quota exhaustion and loss of connection. Verify one Android device and one browser. Record untested hardware honestly. No API key belongs in Expo or Vite.

## C3 · Officer decisions and ownership

Use the existing pages, auth and event stream in `frontend/admin-web/src`. Start at `QueuePage`, `CaseDetailPage`, `DuplicatesPage`, `SlaAlertsPage` and `AuditLogsPage`. Prioritize active hazards, then time-critical work. Give each case a plain-language reason, department, assignee, due time, policy reason, confidence source and recent evidence. Present AI assessments as suggestions. Separate historical evidence from the current ticket. Support officer assignment and a resolution note. Only the filing citizen can close. Show an explicit review-required state for disputed and uncertain cases, and withhold protected pins and contact previews. Do not invent supervisor privileges. No public export of private ticket data.

Demonstrate cluster confirmation and dismissal while preserving every ticket. Show an early risk alert, its trigger, escalation recipient if verified and audit record. Distinguish mock work orders, blocked notification and failed delivery. Debounce search around 300 ms, cancel stale requests and reconcile reconnects. Check offline, loading, empty, error, stale and permission-denied states.

## C4 · Inclusive visual pass

Use [DREAMON](https://github.com/Atharvchaskar008/YCCE-HACKKUMBH2026_DREAMON) as inspiration for spacing, quiet navigation and readable data. Make Takrarsathi's own palette with canvas #F6F7FB, ink #152337, indigo #273C87 and rust #A34317. Use strong Devanagari-capable typography, tabular numbers, status icons with words, a visible focus ring and accessible contrast. One primary action per view. Reserve dimensions for media, use skeletons, reduce motion on request, keep transitions short. Optimistic UI is for reversible local preferences only. No optimistic receipt, assignment or closure.

Check 360px phone, 768px tablet and desktop widths. Use keyboard and TalkBack checks for labels, reading order and screen-reader announcements. Keep the three language paths equally useful. Save redacted screenshots under your evidence directory.

## C5 · Verify and hand off

Use Node 22. Run `npm ci` once in each client and `python docs/organizer/run.py check claude` at the root. Add and run targeted component or contract tests for C1–C3. The build alone cannot verify audio or accessibility. Capture the three walkthroughs in REVIEW.md on synthetic data. For voice log language, important words preserved, location, danger, negation, latency, correction and playback intelligibility. Preserve failed examples. Report paths, evidence, outstanding limitations and the smallest API changes needed. No deployment or publishing.
