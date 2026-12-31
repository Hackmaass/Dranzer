# Takrarsathi | Handoff to Claude Opus

**Project snapshot • 26 December 2026 • HackFusion 4.0 • Maharashtra**

## Start here, Opus

You are the sole implementation agent for Takrarsathi. The owner wants to continue with you alone. Take responsibility for the backend, citizen Android/web app, officer web portal, tests and demo. Earlier instructions split these between two models. Treat the two task lists as one backlog and work through them yourself. Keep the useful checks, privacy constraints and review boundaries. There is no second agent to wait for.

**First assignment.** Inspect the current working tree and remote branches. Preserve any newer work. Reproduce the backend baseline. Then write a failing test showing whether a Water Supply officer can read a different department’s protected case. Implement server-side access control and demonstrate the fix through the API before expanding the officer dashboard. Continue with the priorities below. If newer work already solves a problem, verify it and move on.

The citizen should be able to say what happened in their language, check what the system understood, see which office owns the work, see what happens next and reopen the same case if a reported fix failed. Explain the results to the owner in simple English.

**Constraints from the owner**

- Keep AWS. Deployment decisions are deferred. Work locally with synthetic data and zero new spend. Preserve existing infrastructure, workflows and credentials.
- Start with the backend. Prioritize the organizer’s six capabilities and working demonstrations. Make government adoption possible through configuration. Keep larger ambitions for after the core works.
- Use AI to interpret and explain. Let server policy control permissions, safety, final routing and eligibility for closure. A plausible answer from Gemini cannot override risk evidence.
- Keep changes reviewable. No destructive resets, force pushes, merges into `main`, deployments, real messages, public data sharing or billable calls as part of this handoff. Keep secrets on the server. Never include credentials in reports or traces.

## How to approach the problem and propose a solution

**Start with the point where the citizen loses control.** Imagine you reported a burst pipe yesterday. Water is still running down the road. The app says “Forwarded.” Would you know whether anyone accepted the job, when to expect news, or what to do if the crew repaired the wrong pipe?

That is the problem Takrarsathi should solve. The citizen knows what happened. The administration knows who owns the service. Takrarsathi should connect the two and keep responsibility visible until the outcome can be checked.

**The product promise**

> Tell us once, in your own words. We’ll show you who accepted the work, what happens next, when you’ll hear from us and how to ask a different officer to review the outcome.

Treat this as the proposed service standard. Sections 2 and 4 distinguish existing behavior from work still needed.

### How to assess a feature before building it

1. **Describe one real difficulty in the citizen’s words.** Then ask what the officer would need to act on it. A citizen may know the bus stand and the gate but have no idea who owns a buried pipe.
2. **Follow one case through the current system.** Check the phone, API, saved record, officer queue and resulting action. Identify the first point where the citizen’s expectation and the recorded facts diverge. Tell the owner what you observed and what remains an assumption.
3. **Change one fact and predict what must change.** Switch the language, move the incident to a different gate, add a live wire, remove the location or make the AI unavailable. These checks reveal whether the system understands the situation.
4. **Propose the smallest change that fixes the failure.** Explain the benefit, the trade-off and who remains accountable if the change fails. Decide whether it belongs in the competition demo or the government pilot.
5. **Prove it from both sides.** Show what the citizen sees and which authorized person or service acted. Include one failure case. Give the owner a recommendation in plain English before the technical detail.

For example, the supplied replay matched 800 departments out of 800. In a separate offline check, two people described the same leak in different languages. Both reports reached Water Supply, yet the system created two work orders. A better category classifier alone would leave that failure untouched. The missing distinction is between **a person’s report, the underlying incident and the jobs needed to fix it**.

Use that distinction throughout the design. Two residents can have two private reports about one incident. That incident can require a repair crew and a road crew. Each job needs an owner. One office remains responsible for keeping both residents informed.

### Proposed solution, shown through one incident

Use this fictional walkthrough to guide the design. The times and receipt IDs are examples for a local mock receiver.

> “भोकर बसस्थानकाच्या पूर्वेकडच्या गेटजवळ पाइप फुटलाय. पाणी रस्त्यावर येतंय.”
>
> A pipe has burst near the east gate of Bhokar bus stand. Water is flowing onto the road.

| Moment | What the citizen experiences | What Takrarsathi should do |
|---|---|---|
| Intake | “You said the pipe near the east gate is leaking. Is that correct?” | Keep the original speech transcript editable. Treat the bus stand as a landmark. Ask only for information that changes the action. |
| 10:00 · Confirmed | “Report N-101 received. Waiting for Water Supply to accept.” | Issue the citizen’s reference immediately. Record the proposed destination, policy and reason. Start the acknowledgement clock. |
| 10:08 · Accepted | “Water Supply accepted the job. Next update by 2 pm.” | Store a receipt from the mock receiver against work order W-7. Show the service deadline separately from the next update. |
| Another resident reports it in Hindi | They receive N-102 and private updates. | Check timing, incident location and meaning. After verification, link both reports to one incident and reuse W-7. Keep identities and feedback separate. |
| The crew finds road damage | “The crew reports the leak has stopped. Road repair is pending.” | Keep one lead office responsible for updates. If road restoration is needed, create a separate linked job for Public Works with its own receipt. |
| The promised update is missed | “We missed the update. A supervisor has been alerted.” | Show this only after recording the alert. Require a revised update time. Keep the original due date and the missed promise in history. |
| The citizen disputes proof | “That photo is of the west gate. The east gate still leaks.” | Reopen N-101 under the same ID. Give a different reviewer the claim, evidence and discrepancy. Reassess the shared incident and notify affected reporters privately. |

**What changes when a fact changes?** A different gate may mean a separate asset. Ask before grouping. A wire sparking in the water takes priority over the repair and triggers protected urgent handling. If the department cannot be identified, give a human intake officer responsibility for a tracked case. If Gemini is offline, preserve the report, apply verified rules and request human help wherever meaning is uncertain.

### Design the dashboard around the next decision

| Person | Question the first screen should answer |
|---|---|
| Citizen | Who accepted my report? What changed? When is the next update? Can I say it is still unresolved? |
| Duty officer | Which case needs my action now, why is it first, and what can I do with my permissions? |
| Nodal officer | Which transfers lack acceptance, which promises were missed and which jobs may breach their deadlines? |
| Reviewing officer | What was promised, what evidence was supplied, what does the citizen dispute and who handled the previous decision? |
| District head | Where do handoffs repeatedly fail? Which services have repeat complaints after closure? Show safe aggregates and trends. |

Keep **urgency**, **confidentiality** and **time remaining** separate. A single credible hazard can outrank many routine reports. A medical disclosure needs restricted access even if the service deadline is several days away. Within comparable risk, surface missed promises, approaching deadlines and older work. Explain the order on each row. Use the category master for demo deadlines and a controllable test clock for early warnings. For example, rehearse a warning halfway through the allowed time and a supervisor alert at three quarters. These are configurable demo choices. Urgent danger and a missed commitment need immediate attention.

### Where AI earns its place

Let the model extract facts, preserve negation, suggest a clarification and summarize relevant approved precedents. Show the exact source or rule behind a recommendation. A local service verifies the current jurisdiction, permissions and policy before acting. A human handles uncertainty, protected decisions and disputes. A past closure is evidence about what another officer did. It cannot establish that this citizen’s problem is solved.

If an officer corrects a route, save the original suggestion, correction, reason and policy version for review. A dispute signals that something needs checking. It does not automatically tell us which label was wrong. Verify corrections before adding examples to retrieval. Compare any future model against the existing approach on fresh language and safety cases before it affects live work.

### What to borrow from public services

Use the following as design inspiration. Maharashtra’s approved processes govern a real pilot.

| Reference | Adaptation for Takrarsathi |
|---|---|
| [Singapore OneService](https://www.oneservice.gov.sg/osapp-faq/) | Give an interim update with intended work and an estimated timeline when a fix takes time. |
| [Hong Kong 1823](https://www.1823.gov.hk/en/about-us/service-performance) | Measure how quickly work gets assigned separately from how quickly the underlying problem is fixed. |
| [England’s Housing Ombudsman, section 6.13](https://www.housing-ombudsman.org.uk/app/uploads/2024/09/03.Complaint-Handling-Code-24.pdf) | Assign a different person to the second review. |
| [New York City 311](https://www.nyc.gov/site/311reporting/311-reports/resolution-satisfaction.page) | Ask how the agency handled the request after closure. Also ask if the issue remains fixed. |
| [South Korea’s e-People pilot](https://www.acrc.go.kr/board.es?act=view&bid=62&list_no=106345&mid=a20301000000) | Give officers a draft answer grounded in applicable guidance and earlier cases, with sources to inspect. |

### Define success before adding more features

**Proposed 99% target for a future pilot.** Each month, look at confirmed reports whose acknowledgement window ended that month. Count a success only if the citizen received a reference, a responsible office acknowledged ownership and the citizen received a next-update time within that window. Include missed transfers, unassigned cases and escalations in the denominator. Publish the counts alongside the percentage. This target is an ambition, separate from measured repair outcomes.

Track confirmed fixes, disputed outcomes, recurrence after closure, missed updates and first-time routing by language and area. Record missing feedback separately. Never count silence as satisfaction. Treat unauthorized disclosures and protected auto-closures as release blockers.

**What to show the judges.** During a live demo, invite a judge to change one detail in the leak report. Show which decision changes, the evidence for it and how the citizen’s rights survive the change. If time is tight, protect the acknowledgement receipt, genuine review and privacy checks. Defer automatic retraining, extra dashboards and new infrastructure.

## 1. Where the work lives

| Item | Verified snapshot |
|---|---|
| Private repository | [Atharvchaskar008/Takrarsathi](https://github.com/Atharvchaskar008/Takrarsathi) |
| Integration base | [feat/takrarsathi-organizer-first](https://github.com/Atharvchaskar008/Takrarsathi/tree/feat/takrarsathi-organizer-first) at [e37600dd215c8f505acc4186e9238907db69530b](https://github.com/Atharvchaskar008/Takrarsathi/commit/e37600dd215c8f505acc4186e9238907db69530b) |
| Main at review | `b6fd0e3b97417a4d21298a8b57a66d49944ee6ef`. Organizer-first improvements were on the feature branch. |
| Separate work | [PR #3, verified citizen identity](https://github.com/Atharvchaskar008/Takrarsathi/pull/3) and [PR #4, evidence media security](https://github.com/Atharvchaskar008/Takrarsathi/pull/4) were open against main. Inspect current status and overlapping files before coding. Preserve both authors’ work. |
| Context to read | `docs/organizer/REVIEW.md`, `CONTRACT.md`, `GPT.md`, `CLAUDE.md` and `run.py` in that folder. Then `01_Source_Code/Other_Files/data/README_dataset_notes.txt`, `01_Source_Code/Other_Files/data/dataset_Guide.pdf` and the [official brief](https://hackfusion.in/problem-statement). Read applicable repository instructions. |

Use the private repository only through authorized access. Work from the owner’s authenticated checkout or a supplied repository copy. Use the actual GitHub commit above as the reference. The earlier analysis workspace was a partial checkout with a different local commit ID.

### Safe start in an existing clone

```sh
git status --short --branch
git remote
git worktree list
git fetch origin
git log -1 --oneline origin/feat/takrarsathi-organizer-first
git log --oneline --left-right origin/main...origin/feat/takrarsathi-organizer-first
```

Keep remote credentials out of any transcript. If the owner’s current branch has later changes, compare before choosing a base. When the recorded feature branch is still the best base and both names are unused, create a fresh local worktree. If it already exists, inspect and resume it safely.

```sh
git worktree add -b work/opus-takrarsathi ../Takrarsathi-opus origin/feat/takrarsathi-organizer-first
cd ../Takrarsathi-opus
```

Keep this handoff outside the repository while running the existing scope checks. Use Python 3.11+ (the previous run used 3.12), uv, Node 22 and npm. Use a clean development environment with no production .env, cloud keys, public tracing or external notification channels. Do not connect to a real database for the offline replay.

## 2. What is actually built

| Layer | Implementation and first files to read |
|---|---|
| Citizen | Expo / React Native, Android and web. `01_Source_Code/Frontend/citizen-app/src/api/client.ts` and `screens/ChatIntakeScreen.tsx`, `MyTicketsScreen.tsx`, `TicketDetailScreen.tsx` under `01_Source_Code/Frontend/citizen-app/src`. Existing typed intake, recording, draft and tracking need integration with the revised API. |
| Officer | React / Vite in `01_Source_Code/Frontend/admin-web/src/pages`. Start with `QueuePage`, `CaseDetailPage`, `OfficersTeamsPage`, `DuplicatesPage`, `SlaAlertsPage` and `AuditLogsPage`. Existing dashboard includes maps, history, outreach and an assistant. Verify access on all of them. |
| API and persistence | FastAPI, `01_Source_Code/Backend/app/main.py`, `security.py`, `schemas.py`, `db.py` and `routers/`. PostgreSQL with pgvector when configured, synthetic in-memory mode for local checks. Optional Redis REST cache covers public reference reads for 60 seconds. Routing and policy read source data directly. |
| Workflow | `01_Source_Code/Backend/app/agents/graph.py` runs intake → retrieval and duplicate detection → policy gate → deadline watchdog → action and explanation. Inspect `agents/nodes/`, `services/routing.py`, `draft_review.py`, `gemini_service.py`, `sla_service.py` and `webhook_service.py`. Preserve the early privacy check before retrieval. |
| Actions | Assignment, notification outbox, simulated work orders, dispute/confirmation, event stream, audit and deadline sweeper exist. A simulated dispatch is evidence of a mock action only. Verify delivery receipts, deduplication and supervisor acknowledgement separately. |

**Already on the feature branch.** The server reassesses complaint text, checks jurisdiction and policy, and keeps physical work open after assignment. Protected cases skip shared retrieval and external tracing. There is a narrow auto-resolution path for an accepted directory answer. The backend adds short-clip transcription and a device speech fallback signal. Public demo traces default off. These are meaningful backend improvements. Client wiring, department permissions and live tests still need verification.

### Previous evidence, to reproduce before claiming success

| Check | Earlier result | Limit |
|---|---|---|
| Offline backend | 90 pytest tests passed. Migration validation, preflight and strict evaluation passed. | No real device, production database or vendor call proved by this. |
| 800 supplied examples | On main, 640 correct categories and 649 departments. On the feature branch, 800 correct categories, departments, assignments and deadlines. All 127 protected examples avoided automatic closure. Immediate closures on intake went from 382 to zero. | Synthetic development replay through drafts and submission, history withheld. Fresh judging accuracy is unknown. |
| Alternate wording | 29/32 matched category and department with the live word rules. Three needed clarification. All eight protected examples were held. | `01_Source_Code/Backend/evals/field_phrasing.csv` has already influenced development. It is a regression set. |
| Deadline risk | ROC-AUC 0.6468 on 109 later resolved examples. | Modest ranking ability. Keep deterministic pre-deadline alerts. |
| Duplicates | Eight offline pairs, precision 1.00 and recall 0.75. | Small sample. A recorded cross-language miss is described below. |

The four clarification cases are data rows 1, 8, 11 and 17 in `field_phrasing.csv`. They cover Marathi road damage and unpaid welfare, Hindi missed waste collection and English crumbling asphalt. Improve meaning recognition without copying sentences into the classifier. Preserve clarification where genuinely ambiguous.

## 3. Routing and the officer portal

**Keep two configurations in one product.** The competition uses the supplied district simulation. The brief allows a college or district. Nanded is the sample geography. A future government pilot requires a separately approved office directory, authority rules and deadlines. Leave that configuration disabled for the demo.

### Competition directory

Join `01_Source_Code/Other_Files/data/grievance_category_master.csv` to `01_Source_Code/Other_Files/data/department_directory.csv` using `responsible_department_id → department_id`. Join `01_Source_Code/Other_Files/data/mock_grievance_history.csv` by category ID for evaluation. Read policy flags, default assignee, priority and deadline from the current master at runtime. Preserve all IDs. The following is a cross-check, never a second routing table.

The 20 directory entries cover the same 16 sample talukas. Only 19 receive the 30 service rows. The default assignee is a generic demo duty officer. The example jobs are proposed personas. No employee roster was supplied. An asterisk marks a currently protected category.

| ID | Supplied department | Service rows | Examples | Possible staff role |
|---|---|---|---:|---|
| D001 | Public Works Department | C001, C002 | 57 | Roads engineer |
| D002 | Water Supply Department | C003, C004, C005 | 84 | Water engineer |
| D003 | Sanitation Department | C006, C007, C008 | 73 | Sanitation inspector |
| D004 | Public Health Department | C011, C012, C030\* | 72 | Medical officer |
| D005 | Electricity Distribution Department | C009, C010\* | 48 | Electrical engineer |
| D006 | Revenue Department | C013, C014 | 37 | Land records officer |
| D007 | Rural Development Department | C015 | 32 | Block development officer |
| D008 | Municipal Administration | C016 | 35 | Ward or parks officer |
| D009 | Women and Child Development Department | None | 0 | Welfare programme officer |
| D010 | Social Justice Department | C019 | 28 | Welfare officer |
| D011 | Education Department | C020 | 33 | Education officer |
| D012 | Transport Department | C021 | 30 | Depot manager |
| D013 | Agriculture Department | C022, C023 | 56 | Agricultural extension officer |
| D014 | Animal Husbandry Department | C024 | 33 | Veterinary officer |
| D015 | Food and Civil Supplies Department | C025 | 28 | Supply inspector |
| D016 | Police / Public Safety Liaison | C026\* | 30 | Police liaison officer |
| D017 | District Women Support Cell | C017\* | 29 | Protection caseworker |
| D018 | District Child Protection Unit | C018\* | 32 | Child protection officer |
| D019 | Disaster Management Cell | C027 | 21 | Emergency duty officer |
| D020 | District Grievance Coordination Cell | C028, C029 | 42 | Grievance coordinator |

**Important exceptions.** D009 has no assigned category. Keep the separate D017 and D018 safety routes. D020 is for misrouting and unresolved repeats. An unrecognized complaint needs clarification or assisted intake. Never invent a department to make coverage reach 100%. Keep C023 canal support under D013 in demo mode. Verify actual infrastructure ownership separately in a pilot.

### Government interpretation

The [Maharashtra grievance resolution, 24 August 2016](https://grievances.maharashtra.gov.in/uploads/files/GR_GrievanceManagement_24082016.pdf), [filing guide](https://grievances.maharashtra.gov.in/uploads/files/Precaution_English.pdf) and [officer directory](https://grievances.maharashtra.gov.in/en/officer-contact) distinguish local operational complaints from state policy matters. A nodal officer coordinates. A branch officer seeks field reports and handles the case. A head is accountable within that authority. The public directory establishes designations only. Actual portal permissions require official approval.

| Administration | Published nodal role | Published head |
|---|---|---|
| Nanded district administration | Resident Deputy Collector | Collector |
| Nanded Zilla Parishad | Deputy CEO (HQ) | Chief Executive Officer |
| Nanded municipal corporation | Deputy Municipal Commissioner (HQ) | Municipal Commissioner |
| Nanded police | Deputy Superintendent of Police (Home) | Superintendent of Police |
| Mantralaya, Water Supply and Sanitation example | Under Secretary | Additional Chief Secretary |

These are parallel authorities. A municipal grievance does not automatically climb through the Zilla Parishad, police and Mantralaya. Resolve service, incident location, asset owner, competent office, assigned officer and review authority separately. Record source, version and effective dates. Ask one useful question or retain assisted human ownership if no unique match exists.

For a pipe leak, the competition route is C003 → D002. A corporation water main and a village water scheme can have different authorities. The filing guide also places municipal council complaints with the Collector. Verify the actual asset and current delegation. Keep the original owner accountable until the recipient acknowledges a transfer. Preserve the citizen’s reference, history and clock. Use the master deadlines for judging. The 2016 resolution describes a general 21-working-day process and a five-working-day transfer window. Verify current departmental rules before any pilot. Keep [statutory appeals for eligible notified services](https://lj.maharashtra.gov.in/en/rts-act/) distinct from a dispute in Takrarsathi.

### Access to build first

Today `POST /api/auth/officer-login` issues a single `officer-demo-01` identity behind a passcode. `require_officer` checks the role. The queue’s department filter and the Teams page do not enforce case access. The demo citizen token also needs verified identity before any real use. Review PRs #3 and #4 before duplicating work.

Use individual staff accounts, server-managed active postings and default denial. Check role, requested action, tenant, jurisdiction, department, office, assignment, purpose and any required case-specific clearance. Derive grants from the authenticated user. Ignore self-selected permissions. Use synthetic users for the demo. Add MFA and verified staff provisioning before a pilot.

| Proposed user | Minimum necessary access |
|---|---|
| Citizen | Own tickets, safe updates, evidence, confirmation, dispute and review status. Never another reporter’s details. |
| Field worker | Assigned work item, repair site and progress or proof upload. No citizen contact list or final closure. |
| Branch officer | Assigned ordinary cases, field requests, progress and proposed resolution with evidence. |
| Nodal officer | Masked queue in their own office, assignments, transfers and early warnings. |
| Head or delegate | Own authority’s aggregates and specifically assigned escalations. Independent review of disputed work. |
| Cleared specialist | Minimum details for the expressly granted protected case, safe contact through a separate service. |
| Auditor / IT administrator | Separate roles. Redacted events for audit, user and service administration for IT. No default case browsing or self-elevation. |
| AI_SYSTEM | Scoped machine jobs, sanitized features, recommendations and permitted lookups. No unrestricted database or identity access. |

Enforce the same rule before list, detail, search, count, attachment, export, map, event stream, assistant, cache and update operations. Test same department in another office, a revoked posting, a URL copied between users, a head opening private medical evidence, and two people linked to one incident. Include positive tests for authorized users. Keep sensitive case details out of summaries, notifications and aggregate views that identify a person.

## 4. The next implementation passes

If there is only one short sprint, preserve the following order. Stop adding features in time to verify the three walkthroughs. The earlier estimate was eight hours. Recheck remaining time with the owner’s latest schedule.

### A. Secure intake and ownership

1. After access tests, close the legacy path that accepts a missing draft token. Bind drafts to the citizen, original and edited text, category, language, incident location, anonymity, evidence and safety flags. Recheck current policy on confirmation. Test missing, changed, expired, cross-user and replayed drafts.
2. Give unknown cases a traceable assisted-intake path. Prevent double submission and repeated work orders with idempotency keys and transactional persistence. Test retries after timeouts, competing requests and database restarts.
3. Recheck stalking submitted under parks, live wires under potholes and private medical disclosures under ordinary clinic complaints. Any danger can increase scrutiny. Low confidence, conflicting evidence, sensitivity or identity hiding must block automatic closure. Do not let the client, model, retrieved case or edited draft downgrade protection. Never automate rejection or a legal finding.
4. Record severity, urgency and estimated people affected with sources and uncertainty. Raw report count is insufficient. Show a supervisor warning before the deadline and record who acknowledged it. On dispute, reopen the same ticket, preserve the deadline history and assign an independent reviewer. Distinguish escalation requested from received.

### B. Wire both clients

Use `01_Source_Code/Backend/app/schemas.py` and the running OpenAPI schema as the final contract. Read `docs/organizer/CONTRACT.md` for request fields.

- Ask for the incident taluka and landmark. Remove assumed Nanded or Vazirabad defaults. Keep original text and any translation separately editable. Handle Marathi, Hindi, English and mixed speech.
- Prefer genuinely offline device recognition where available. For consented synthetic clips, `POST /api/media/transcribe` returns a transcript without submitting. Support Android M4A and browser WebM/Opus. Preserve text and offer typing, retry or device speech on silence, missing permission, timeout, 403, 422 or 503.
- Use `POST /api/grievances/intake-draft` after transcript correction. Show the suggested department, urgency, missing details and review reason. Refresh after edits. Send the latest `draft_token` and explicit `confirmed_by_citizen=true` to `POST /api/grievances`. Avoid resending audio. Treat `answer_acknowledged` as a separate opt-in for a displayed eligible answer. On 409 refresh. On uncertain success reconcile with `GET /api/grievances/my` before retrying.
- For `POST /api/tts`, send localized text. On HTTP 204, `device_required`, empty audio or old silent fallback, use an available device voice or show a clear text fallback. Use Expo Speech on Android and browser synthesis on web when supported. Read private text only on explicit request using a private path.
- Keep optional Sarvam speech disabled unless an authorized, consented synthetic test has a confirmed zero-cost allowance. Treat Saaras and Bulbul as candidates. Compare 24 fictional clips, six per language group including mixed. Score danger, negation, location, numbers, corrections, intelligibility and p95 time. Use a physical Android device and browser. Record untested paths honestly.
- Officers need a prioritized queue, ownership, deadline, AI summary, sentiment, confidence source, policy reason, precedent evidence, duplicate groups and action receipts. Respect scope and accessibility. Give the citizen a clear timeline and an explicit dispute button. Do not display a successful handoff until the backend records it.

### C. Prove memory, grouping and action

Reproduce this earlier offline miss at the same incident location within the same time window.

1. “A water pipeline is leaking outside Bhokar bus stand.”
2. “भोकर बसस्थानकासमोर पाईप फुटला आहे.”

Both reached D002. The second missed the English incident and caused another simulated work order. Write a regression test before changing matching. Combine multilingual meaning, normalized landmarks or asset identity, service, time and geography. Include a nearby but different pipe as a negative example. Expect two private tracking IDs and separate updates, with one active work order for one verified incident. Permit the officer to split a mistaken group. A live wire at the location requires protected urgent handling.

Verify real pgvector retrieval in a disposable local database if available. Show why the top examples help. Treat precedents as supporting evidence. Keep protected cases out of shared retrieval. Record a mock API/webhook receipt on routing, resolution and escalation, including retry outcomes. A repair order keeps physical work open. Request evidence or citizen confirmation before final closure according to policy.

## 5. Government data and AI boundary

These are design recommendations for a future government pilot. No government integration, permission to use real complaints or approved production hosting was established.

- **Data.** Keep the 800 rows unchanged. Add [Local Government Directory](https://www.data.gov.in/catalog/local-government-directory-lgd) codes, [Nanded local bodies](https://nanded.gov.in/en/public-utility-category/municipality/) and department-approved asset registers as separate, versioned reference data. [CPGRAMS state reports](https://www.darpg.gov.in/documents/reports/cpgrams-monthly-report-state-UDN2QTMtQWa?pageTitle=CPGRAMS-Monthly-Report-State) can inform workload comparisons. No approved public collection of raw Nanded complaints was verified. Avoid scraping personal grievances. Build a sealed evaluation set of 30 categories × four independently written variants, plus hazards, mixed issues and out-of-area cases. Exclude it from prompts, retrieval and tuning. Report wrong routes and clarifications separately.
- **Mask before AI.** Process raw voice, OCR and safety checks inside the approved boundary. The current regex scrubber and optional media consent alone cannot assure privacy. Detect names across scripts, identifiers, phones, addresses, landmarks, schools and indirect identifying details. Strip image metadata, redact faces and plates. Keep identity, evidence and precise dispatch location separately encrypted and permissioned. Preserve negation and risk. A sanitized model input could be “Pipe burst near a public transport stop, ongoing two days, three households affected.” Give the authorized repair service a separate site reference. Reversible tokenization remains personal data.
- **Vendors and logging.** Review [Gemini terms](https://ai.google.dev/gemini-api/terms). Unpaid services prohibit submitting personal, sensitive or confidential information. Use fictional demo data. Keep protected or uncertain cases out of external models, shared vectors, public traces and shared caches. A public judging trace must be an isolated synthetic project with safe fields. No real contact or exact site should appear.
- **“NCP server” is ambiguous.** Assume [MCP, Model Context Protocol](https://modelcontextprotocol.io/specification/2026-07-28/server/tools), only as a future option. If the owner meant NIC, that is a hosting or government infrastructure discussion. No official Aaple Sarkar MCP endpoint was verified. Start with typed internal functions. An approved server could expose `get_policy`, `lookup_owner` and `find_safe_precedents` with [per-call authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization). No raw SQL, contact lookup, arbitrary URL, export or direct closure. Treat complaints and retrieved text as untrusted data. The backend validates proposed actions, logs decisions and uses only approved APIs. [API Setu](https://docs.apisetu.gov.in/document-central/explore-apisetu/Overview.html) is a discovery option subject to publisher approval.
- **Legal review before real data.** Check the [Maharashtra State Data Policy](https://gr.maharashtra.gov.in/gr/202504171543366916/mr) on classification, masking, retention and approved hosting. It prioritizes state data-centre storage for sensitive and restricted data. Existing demo AWS is no evidence of approval. Review the [DPDP Act](https://www.indiacode.nic.in/bitstream/123456789/22037/1/a2023-22.pdf), [phased commencement](https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf) and [Rules](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf). As of this snapshot, many core provisions are scheduled for May 2027. Recheck dates at pilot time. Obtain department and legal review of purpose, authority, notice, access, processors, children’s data, incident handling and [public-records retention](https://bombayhighcourt.gov.in/bhc/libweb/legislation/acts/2006.04.pdf). Where [POCSO section 19](https://www.indiacode.nic.in/bitstream/123456789/15303/1/pocso_act%2C_2012.pdf) applies, mandatory reporting to the Special Juvenile Police Unit or local police cannot wait for a normal ticket deadline. Use mock actions only in the hackathon.

## 6. How one Opus session can run the existing checks

The repository runner names two historical tracks. `check gpt` runs local backend commands. `check claude` builds the officer web app and type-checks the citizen app. Neither command invokes a model. The runner validates changed paths before **and** after testing, including untracked files. A combined client and backend diff will fail its historical scope guard.

On a clean feature worktree, record the integration base. Complete the backend pass first. Use the following checks there. Save the SHA if the shell session changes.

```sh
OPUS_BASE=$(git rev-parse HEAD)
python docs/organizer/run.py check gpt --base "$OPUS_BASE"
```

After backend changes, repeat the same check against the recorded base. If the reviewed backend changes have been committed locally and the tree is clean, record the client base before client edits. Run the client checks after installing locked dependencies.

```sh
CLIENT_BASE=$(git rev-parse HEAD)
(cd 01_Source_Code/Frontend/admin-web && npm ci)
(cd 01_Source_Code/Frontend/citizen-app && npm ci)
python docs/organizer/run.py check claude --base "$CLIENT_BASE"
```

For combined verification, review the whole diff and run the underlying tests directly. Keep the original scope checks intact. The following block uses a POSIX shell from the repository root, with disposable local outputs. Compare against the current runner in case it has changed.

```sh
(
  set -eu
  checks=$(mktemp -d)
  cd 01_Source_Code/Backend
  uv run --frozen python -m pytest -q --basetemp "$checks/pytest"
  uv run --frozen python scripts/run_migrations.py --check
  uv run --frozen python scripts/preflight_check.py
  uv run --frozen python -m evals.eval_suite --strict --json-out "$checks/gates.json"
  uv run --frozen python -m evals.field_check
  uv run --frozen python -m evals.routing_replay
  cd ../frontend/admin-web
  npm run build
  cd ../citizen-app
  npx --no-install tsc --noEmit
)
```

Add targeted authorization, retry, dispute, client and multilingual integration tests. Inspect actual outputs. The runner cannot establish real speech quality, production security or deployment readiness. If something is unavailable, document the blocker and complete independent work.

## 7. Definition of done for the hackathon

[HackFusion’s published rubric](https://hackfusion.in/problem-statement) gives 20% each to problem understanding and working implementation, 15% each to innovation and feasibility, and 10% each to responsible AI, accessibility and traceability/demo. Judges use fresh scenarios. The six capabilities are confirmed multilingual intake, policy enforcement, precedent retrieval, duplicate grouping, early warnings and real backend action in the mock system.

Prepare a clean README, an isolated synthetic live trace link checked signed out, and a 2–5 minute walkthrough. Obtain the owner’s approval before publishing. For every AI action, log `AI_SYSTEM`, model, time, confidence and its source, applicable policy, safe evidence IDs, concise decision rationale and outcome. Show trace steps and verifiable reasons. Keep private model deliberations and raw sensitive content out of logs.

| Demo | What must be visible |
|---|---|
| 1. Eligible routine case | “Which department handles potholes?” Show Public Works, explicit acceptance, eligible automatic resolution and a dispute option. This is the project’s proposed routine example. A request to repair a pothole stays open. |
| 2. Sensitive case | Stalking described as a park problem or a live wire described as road damage. Show the server override, immediate restricted review, masked actor views and no automatic closure. |
| 3. Duplicate and escalation | Use the Bhokar pair. Show separate references, verified shared work, pre-deadline warning, mock receipt, officer evidence, dispute and same-ID reopening with a real review assignment in the demo. |

Only after the above works, consider a transfer-acceptance timer, privacy-safe recurring incident insights, approved officer corrections and shadow evaluation. Keep automatic retraining and new infrastructure out of the critical path. For visual polish the owner likes [DREAMON](https://github.com/Atharvchaskar008/YCCE-HACKKUMBH2026_DREAMON) as inspiration. Preserve Takrarsathi’s own identity, clear Devanagari, accessible contrast and responsive layouts.

**How to report back.** Give the owner a short plain-English account of what worked, which cases failed, files changed, tests actually run, simulated versus live evidence, and the next highest-value fix. Distinguish completed work from design proposals. Continue with Opus alone.
