# What the organizers ask for, and our proof

Source: https://hackfusion.in/problem-statement (read again on 30 December: the same requirements and the same three data files). Filled in on 27 December, after the final test.
State is only `works`, `partly` or `missing`. Proof is a test, a picture, a live case or a trace, never a feeling.

| # | Requirement | Step | State | Proof |
|---|---|---|---|---|
| 1 | Text and voice in Marathi, Hindi and English, also messy everyday speech | 2, 3, 4 | works | Final test of 27 December: 30 new complaints in Marathi, Hindi and English, 5 of them spoken (all 5 ended as expected). Real speech with real people's voices is not tried |
| 2 | A structured draft: category, description, place, urgency, missing details | 2, 5 | works | The card before the yes: what, type (our guess), place, since when, urgency (`test_the_card_shows_type_urgency_and_what_is_not_told`) |
| 3 | The citizen confirms before anything is filed | 2 | works | Nothing is filed before a clear yes (`test_the_question_that_helps_most_comes_first...`, `test_the_person_can_change_something_before_the_yes`) |
| 4 | Category Master is the only truth for department, deadline and flags | 1 | works | `test_safety_survives_new_category_ids`, `test_policy_flags_are_not_hard_coded_in_router`, `test_dynamic_category_flag_change_overrides_behavior` |
| 5 | Sensitive and identity-hiding cases stay with a human, never closed by the AI | 1, 2 | works | `test_policy_gate.py`; in the final test the child, swords and medical complaints waited for an officer |
| 6 | A confidence limit decides between automatic work and a human | 1 | works | Below 0.85 an officer decides (`test_nothing_fits_goes_to_an_officer`); seen in the final test as LOW_CONFIDENCE_HOLD |
| 7 | Similar past cases from a vector store, shown as support, not as the decision | 1, 5 | works | Five past cases on every ordinary case page, marked as help only (`Memory Agent` in the dashboard journey picture) |
| 8 | Duplicates grouped by meaning, place and time. Every case keeps its number and gets its own updates | 2, 5 | works | `test_duplicate_complaints_are_grouped_without_silent_merging`, `test_incident_matching.py`; the final test linked the second bus stop report |
| 9 | Late and returning cases are found early, with an alert before the deadline | 5 | works | Fixed alerts at half and three quarters of the time, then one message for each step to the supervisor's phone and mail (`test_messages.py`); a real message needs live mode and `SUPERVISOR_PHONES`. The risk number stays a rough guide: ROC-AUC 0.63 on unseen cases, because the made-up history holds no more signal |
| 10 | Real actions: case saved, department set, webhook or work order, status message | 2, 6 | works | Saved case, department, work order, status in the app: `test_delivery.py`, `test_work_order_email.py`, `test_updates.py`. On the live system work orders are recorded as simulated until a department address or webhook is set |
| 11 | Work order or alert when a case is routed, resolved or escalated | 5, 6 | works | Routed, resolved and escalated each send a signed order, once. On this computer a mock department receives them over HTTP (`test_messages.py`). A real department needs its webhook or the Gmail keys and live mode |
| 12 | Every AI action logged as `AI_SYSTEM` with model, confidence, time and reason | 5 | works | `test_every_ai_action_of_a_spoken_complaint_is_logged`, `test_the_question_that_the_ai_chose_is_logged_with_its_model`, `test_a_photo_that_the_ai_read_is_logged` |
| 13 | Live trace of the agents, public link, no personal data in it | 5, 7 | works | `test_the_real_library_sends_a_public_trace_without_personal_data`; two live TEST cases of 27 December had trace links that open without signing in. Needs a correct `LANGFUSE_PUBLIC_KEY` for new traces |
| 14 | Citizen chat to file and to follow a complaint | 2, 3 | works | The chat files and follows complaints: browser journeys in three languages |
| 15 | Officer list: AI summary, mood, confidence, reason, duplicate groups, late alerts | 5 | works | Every row shows summary, mood, how sure, reason, similar reports and late signs (`test_the_list_counts_the_linked_reports`; dashboard journey) |
| 16 | Citizen confirms or disputes a solution. A dispute opens the case again | 2 | works | Is it really fixed? in the chat; a dispute opens the same case (`test_lifecycle.py`, browser journey) |
| 17 | Extra: email or WhatsApp updates | 6 | works | Each change goes out by itself by WhatsApp, else SMS, and by mail, in the citizen's language, only to a checked number, never for a protected case (`test_messages.py`). Really sending needs live mode and `TWILIO_WHATSAPP_FROM`; not yet tried with a real phone |
| 18 | Extra: map of problem areas | 5 | works | District map page with problem areas (OpenStreetMap). A sensitive or hidden-identity case is only counted for its taluka, never shown as a point |
| 19 | Extra: photo before and after | 5 | works | Field worker's photo beside the citizen's photo; the comparison is logged (`test_comparing_the_repair_photos_and_a_late_alert_are_logged`) |
| 20 | The AI never rejects, blames or closes a sensitive case | 1, 2 | works | `test_only_the_citizen_closes`, no path rejects a complaint; sensitive cases are never auto closed |
| 21 | Priority from severity, urgency and people affected, not from the number of reports | 1 | works | `test_priority.py`: claims alone never make a case critical, the number of reports does not count |
| 22 | Every decision explained: confidence, past cases, exact rule | 5 | works | Case page: how sure, reason, five past cases, the rule that decided (Rule and trace) |
| 23 | AI text is never shown as a fact: "AI suggestion, not verified" | 5 | works | `AI suggestion, not verified` on the list and the case page (dashboard journey picture) |
| 24 | README with the mock APIs and the architecture | 7 | works | [README.md](../../README.md): architecture and the table of real and simulated parts |
| 25 | Demo of 2 to 5 minutes: one auto-resolved, one sensitive with a human, one duplicate or late case | 5, 7 | works | `node tests/demo_video.mjs` records all three scenes in the real apps, with captions. The words to say are in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) |

The auto-resolved case: a simple question that the official list answers. The chat answers it, asks whether to save it, and
saves it as `Auto-Resolved` only after a clear yes. The citizen can still say that the answer did not help.
