# Nivaran: hand-over (27 December 2026)

Start here. This file is newer than README.md and docs/, which still describe parts of the older form-based app.

## Live

| Part | Address |
|---|---|
| Server | https://nivaran.3.105.246.159.sslip.io (check: /api/health) |
| Officer dashboard | https://nivaran-command-centre.vercel.app |
| Citizen app in the browser | https://nivaran-nanded.vercel.app |
| Code | https://github.com/Atharvchaskar008/Nivaran |

## Start on a new computer (no keys, no database)

Install Git, [uv](https://docs.astral.sh/uv/) and [Node 22 or newer](https://nodejs.org). Then, on Windows or Mac:

    git clone https://github.com/Atharvchaskar008/Nivaran.git
    cd Nivaran
    uv run start.py

- Dashboard: http://localhost:5173, name `collector`, password `nivaran-on-this-computer`
- App: http://localhost:8081, any made-up phone number, code `123456`
- On an Android phone in the same Wi-Fi: `uv run start.py --phone`, then scan with Expo Go (https://expo.dev/go)
- Nothing here reaches the live system. Cases vanish when you stop it.
- An earlier version of start.py ran well in a fresh copy on Windows. The last changes were not re-run, and it was never run on a Mac.

## What works

- One chat for citizens in Marathi, Hindi and English: type, speak or send a photo. At most three questions, the place is always asked, nothing is filed without a clear yes.
- Danger shows emergency numbers (112, Tele-MANAS 14416) and sends the case to a person. Sensitive and unsure cases are held for an officer.
- Sorting: Sarvam Prism, then Gemini, then an officer. 30 types, 20 departments. Duplicate reports are linked.
- Officer logins by role; each sees only their own work. Make new logins on the page "Logins".
- Updates show in the chat; "not fixed" reopens a case. "Open in Gmail" and "Send on WhatsApp" buttons for officers.
- Last test with 30 new complaints: 26 sorted as expected, the other 4 were held for an officer.
- [Demo script](docs/harness/DEMO_SCRIPT.md) and [requirements with proof](docs/harness/REQUIREMENTS.md).

## Simulated

- `NOTIFICATION_MODE=mock`: no real calls or emails leave the system. Login codes by SMS are real on the live site.
- Voice was tested with computer voices only, not with real people.

## Open and known problems

1. The new Android app is not confirmed: build `c68e0fcd-0cc8-4e5a-8406-1d97c72c8859` on 27 December passed `npm ci` and `npx tsc --noEmit` but failed inside Gradle while Expo reported degraded performance (intermittent dependency download failures on `status.expo.dev`). All other 7 of 8 checks on `2837cd5` passed (`CI & Deploy`, EC2 deploy, Gitleaks, both Vercel sites).
2. README.md and most of docs/ are outdated.
3. `GOOGLE_MAPS_API_KEY` is missing. `TEST_CONTACTS` is set in GitHub Secrets (replace with real Twilio-verified test phones if still using placeholder numbers). `LANGFUSE_PUBLIC_KEY` should be verified/fixed (the right one starts with `pk-lf-`), and check that a public trace link opens in an incognito window without signing in.
4. The type shown before the citizen says yes can differ from the filed type; such cases are held for an officer.
5. Fixed on 27 Dec: citizen disputes are now capped at `MAX_DISPUTES = 5` (idempotent retry still allowed, 6th returns 409), and `update_calls` now handles missing categories, dedupe races, and post-Twilio status DB errors without 500s or unhandled thread crashes. Still open: SMS/calls could repeat if saving fails before Twilio returns, and arbitrary third-party names typed in free text are not always redacted (only known names/phones/emails and common self-introduction patterns).
6. Videos from citizens are not built.

## Keys (GitHub, Settings, Secrets and variables, Actions). Never write a value in a file.

| Name | Turns on | Get it from |
|---|---|---|
| `GEMINI_API_KEY` | explanations, duplicate search, backup sorting | aistudio.google.com |
| `SARVAM_API_KEY` | listening, speaking, sorting, writing (credit is low) | dashboard.sarvam.ai |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | update calls | console.twilio.com |
| `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID` | login codes by SMS | console.twilio.com |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `WORK_ORDER_EMAIL_TO` | work-order email to a department | myaccount.google.com/apppasswords |
| `TEST_CONTACTS` | the only numbers contacted first: `+919812345678,+919876543210`, or `everyone` | you choose |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | public trace links | cloud.langfuse.com |
| `GOOGLE_MAPS_API_KEY` | area name from GPS | console.cloud.google.com |
| `DEMO_OFFICER_PASSCODE` | first officer password (name `collector`) | you choose |
| `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` | server update | AWS |
| `EXPO_TOKEN` | Android build | expo.dev, Access tokens |

The variable `NOTIFICATION_MODE=live` makes calls and emails real. Leave it off until Atharv says yes.

## Where to change things

| To change | File |
|---|---|
| Chat steps | backend/app/services/chat_service.py |
| Sentences the chat says | backend/app/services/chat_words.py |
| Reading place and time | backend/app/services/chat_rules.py |
| The AI-chosen question | backend/app/services/chat_question.py |
| Type and danger | backend/app/services/sorting_service.py |
| Officer explanation | backend/app/services/case_brief.py |
| Logins and roles | backend/app/services/officer_accounts.py |
| Update calls | backend/app/services/update_calls.py |
| API addresses | backend/app/routers/ |
| Dashboard screens | admin-web/src/ |
| App screens | citizen-app/src/screens/ |
| Deploy and Android build | .github/workflows/ |

## Test, go live, go back

    cd backend && uv run pytest -q
    cd admin-web && npm run build
    cd citizen-app && npx tsc --noEmit && npm test

- **Pushing or merging into `main` changes the live system.** Tests run, the server is updated, Vercel publishes both sites, and an Android build starts if citizen-app changed.
- Go back: `git revert -m 1 <merge commit>` on main, then push. See docs/harness/DEPLOY.md.

## Android app

- New version: merge an app change into main, or GitHub, Actions, "Android APK Build (Expo EAS)", Run workflow. The install link is at the end of the run's log.
- Install: open the link on the phone and download. If Android warns about an unknown app, tap Settings, allow this source, go back and tap Install. No Expo account is needed.
- Test before going live: `uv run start.py` in the browser, or `--phone` with Expo Go.

## Accounts

GitHub is enough to develop and go live. Ask Atharv for others only when needed: Vercel (site settings), AWS (server), Supabase (database), Expo (build logs), Twilio, Sarvam, Google AI Studio, Langfuse, Gmail.

## Rules that must not be broken

- Never commit .env, keys or passwords. Keep the repository private.
- Nothing is filed without a clear yes. Sensitive cases go to a person and hide identity. The AI never rejects or promises.
- Never show "sent" for something that was not sent.
- Never change `CITIZEN_IDENTITY_PEPPER` or `JWT_SECRET` on the live server.
- The phone agent and Twilio call code belong to a teammate. Do not change them without that person.
- Never weaken a test or a safety rule.

## Incoming calls and dashboard design

- A call can use the same chat: `POST /api/chat` with `message_id`, `language` (`mr`, `hi`, `en`) and `text` or `button`, using a citizen token. Speak the reply text.
- Design: change admin-web/src freely, but keep the role rules on the server, the "AI suggestion, not verified" mark, and the "opened in Gmail / WhatsApp" wording.

## Next tasks

1. Get a green Android build and install it.
2. Add `GOOGLE_MAPS_API_KEY`, replace `TEST_CONTACTS` with real verified test numbers if needed, verify/fix `LANGFUSE_PUBLIC_KEY`, and open one public Langfuse trace link in an incognito window to confirm no login is required.
3. File up to 3 TEST complaints on the live site and follow one to closing.
4. Update README.md and docs/.
5. Incoming calls, then short videos.
