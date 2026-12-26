# Backend status

Every backend item from GPT's plan ([GPT_HANDOFF.md](GPT_HANDOFF.md) sections 3 to 5, and packets G1 to G5 on
`feat/nivaran-organizer-first`), checked against the code on `harness/build`.

**Done** has a test or a measurement. **Partial** says what is missing. **Missing** is not built.

| # | Item | Status | Proof, or what is missing |
|---|---|---|---|
| **Intake and policy** | | | |
| 1 | Safety words win over a harmless category, in every language | Done | `test_routing_safety.py::test_sensitive_text_overrides_routine_category_even_with_signed_draft` |
| 2 | Policy, department and deadline read from the Category Master | Done | `test_known_gaps.py::test_safety_survives_new_category_ids` |
| 3 | A missing department is an error, never a guess | Done | `test_known_gaps.py::test_missing_department_is_not_replaced` |
| 4 | A missing or unknown place is asked for, never assumed | Done | `test_known_gaps.py::test_missing_place_is_not_invented`, `test_unknown_place_is_not_changed` |
| 5 | Nothing is filed without an explicit confirmation | Done | `test_known_gaps.py::test_confirmation_is_never_assumed` |
| 6 | Draft signed and tied to the citizen, text and category | Partial | `test_draft_token_cannot_be_reused_or_forged`. Without a valid draft the server reads the text again instead of refusing. Place, photo and anonymity are not in the signature |
| 7 | Unclear complaint: one question, then a person | Done | `test_follow_up.py`: English, Marathi and Hindi; never asked twice; danger is never delayed |
| 8 | Resubmitting never creates a second case | Done | `test_parallel_retries_make_one_ticket`, `test_resubmitting_after_a_restart_returns_the_same_case` |
| 9 | Paid AI calls are limited | Done | `limit_ai_use` in `security.py` |
| 10 | Automatic rejection never happens | Done | No code path rejects a complaint |
| **Answers and speech** | | | |
| 11 | Auto-resolve only a directory question, closed when the citizen accepts | Done | `test_information_answers.py`: answers come from the Category Master and directory, in three languages; repairs and private matters never qualify |
| 12 | Marathi, Hindi and English speech in and out | Partial | `test_speech.py` with a fake Sarvam: no credit, too many requests, timeout, silence, bad audio and clips over 30 seconds all fall back. On 26 December 2026 the real Sarvam understood computer-made clips in all three languages, also as a phone recording (m4a) with loud noise, and read the status aloud. Not tried with real people's voices |
| 13 | Compare speech services on 24 recorded clips | Missing | Needs real recordings |
| **Access** | | | |
| 14 | Officers see only their department, everywhere | Done | `test_department_access.py`, `test_break_access.py`: lists, details, search, photos, live events, assistant, changes. Each desk has its own passcode; the department comes from the signed login. A private case moves between desks only through the supervisor, by any route. A bribery complaint is seen only by the supervisor until released. Not covered: a bribery complaint in an already private category (police, for example) goes to that desk |
| 15 | Citizen login, ownership and private photos (PR 3 and 4) | Done | `test_citizen_auth.py`, `test_media_security.py` |
| 16 | Named staff accounts, MFA, office and posting checks | Missing | Pilot work, not for the demo |
| **Memory and groups** | | | |
| 17 | Private cases never evidence, compared, grouped or embedded | Done | `test_incident_matching.py::test_private_*`, `test_break_access.py`. Gemini still reads the first complaint text, with phone numbers and the citizen's own name removed. The name of a third person in the text cannot be recognised |
| 18 | Same leak reported in two languages is recognised (Bhokar pair) | Done | `test_incident_matching.py::test_same_leak_in_other_words_and_languages_is_one_group` |
| 19 | Nearby but separate problems stay separate | Done | `test_incident_matching.py::test_nearby_but_separate_problems_stay_separate`. Two pipes at the very same landmark are still suggested as one; an officer splits them |
| 20 | One active work order for one confirmed incident; officer can split a group | Partial | `test_a_confirmed_group_gets_one_work_order`, `test_officer_takes_one_case_out_of_a_group`. If two orders were sent before the officer confirmed the group, neither is cancelled |
| 21 | Past cases are evidence only | Done | `policy_gate.py` never reads them |
| **Work, deadlines and disputes** | | | |
| 22 | Only the citizen closes a case | Done | `test_known_gaps.py::test_only_the_citizen_closes` |
| 23 | Resolved needs a note | Done | `test_known_gaps.py::test_resolved_needs_a_note` |
| 24 | Dispute reopens the same case | Done | `test_lifecycle.py`; one shared rule in `case_lifecycle.py` |
| 25 | Dispute reviewed by a different officer | Missing | Step 6 or later |
| 26 | Work orders signed, retried, failures visible, one active order per case | Done | `test_delivery.py`, `test_break_work.py`: the case, its order and the audit entry are saved together or not at all; an old order cannot resolve a disputed case. Only tried with a fake receiver |
| 27 | Citizen messages: failures visible, never sent twice | Partial | `test_reliability.py`, `test_break_work.py`: WhatsApp and app messages are recorded before they are sent. SMS and calls are the friend's part and can still repeat if saving fails. No real message was sent |
| 28 | Deadline check reads every open case | Done | `test_known_gaps.py::test_deadline_check_reads_every_open_case` |
| 29 | Alert reaches a supervisor and is acknowledged | Done | `test_a_late_case_reaches_the_supervisor_until_seen`. Shown in the dashboard; no phone message to the supervisor |
| 29a | 500+ cases, simultaneous updates, a lost database | Done | `test_600_cases_*`, `test_break_work.py`, `test_break_failures.py`. On 26 December the real server took 400 complaints from 25 people at once while the database connections were cut: 398 saved, 2 told to try again, none lost or half saved |
| 30 | Priority explained: severity, urgency, people, vulnerable people | Done | `test_priority.py`: reasons shown to officers and kept in the audit log; claims are marked "not checked" and can never make a case critical |
| 31 | Officer correction stored with a reason | Done | `test_delivery.py::test_officer_corrects_routine_to_sensitive` |
| **Traces and operations** | | | |
| 32 | No citizen's words in a trace | Done | `test_traces.py`: only listed fields are sent, everything else is withheld |
| 33 | Trace shows Intake, RAG, Policy, Decision, Action | Partial | `test_traces.py` records everything that would leave the server. Private cases get no public link and no topic. Not checked with real Langfuse keys |
| 34 | Real PostgreSQL and pgvector run | Done | The whole test suite passes on a throwaway PostgreSQL with pgvector (6 tests that look inside memory are skipped), plus `test_postgres_live.py`: upgrade from migration 003, restart, same tables from both SQL files. It found and fixed a freeze when more than eight requests came at once. Not run on Supabase itself |
| 35 | District names and coordinates in one settings file | Partial | `data/district.json`, `test_district.py`; the app and dashboard read it through `GET /api/district`. The phone call script still says "Nanded" (friend's part), and so do the demo stories |
| 36 | Redis cache, self-training, MCP server, state-wide rollout | Not planned | Owner's decision |
| 37 | Several departments on one incident | Not started | Ask the owner first |

## Agent 4's 36 faults

Fixed with a test each, on 26 December: all 9 High (1 to 9) and 16 of 18 Medium. Of the Low ones, 28 and 29.
The tests are in `test_break_access.py`, `test_break_work.py`, `test_break_inputs.py`, `test_break_failures.py` and
`test_break_ai.py`. The fixes for 2 and 3 were tested with a stand-in for Gemini, not with the real one.

Still open:

| # | What | Why |
|---|---|---|
| 22 | SMS and calls can go out twice if saving fails | Friend's code; WhatsApp is fixed |
| 24 | A citizen can dispute without limit | Later; no data is lost |
| 26 | A login lives up to 8 hours after its passcode is removed | Later; changing `JWT_SECRET` ends all logins at once |
| 30, 32 to 35 | Small ones, see the table in `AGENT_4_HANDOFF.md` | Later |
| 31, 36 | Two 500 errors in the phone call answers | Friend's code |

Rules that are new since then:

- Work goes out automatically only when the citizen's own words fit the category too. Gemini alone is not enough.
- The assistant never reads citizens' words. Every answer ends with numbers counted from the records.
- A live server does not start without `DATABASE_URL`.
- One address may ask for 30 login codes in 5 minutes; one phone number still only 5.
- A complaint has 5 to 10,000 characters. All AI calls for one submission share 25 seconds.
