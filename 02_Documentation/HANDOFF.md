# Takrarsathi: hand-over

> Working note of the team, kept as written on 27 December 2026. For the current state read [README.md](README.md).

For Omkar, who takes over the development. State of 27 December 2026.

The project is yours to work on: design, code, features and services. Change what you like. Only the rules in
[section 10](#10-rules-that-protect-people-and-the-live-system) protect people and the live system.

**Contents:** [the project](#1-the-project) · [live now](#2-live-now) · [done](#3-what-is-done) ·
[open](#4-what-is-open) · [full access](#5-get-full-access) · [run it](#6-run-it-on-your-computer) ·
[change and publish](#7-change-test-publish-go-back) · [Android](#8-android-app) · [keys](#9-keys) ·
[rules](#10-rules-that-protect-people-and-the-live-system) · [next](#11-next-tasks)

## 1. The project

Takrarsathi is a complaint system for Nanded district, built by Team Dranzer for HackFusion 4.0 (*Agentic AI for
Intelligent Grievance Redressal*). A citizen tells a problem in one chat, in Marathi, Hindi or English, by voice, text
or photo. The system finds the type, department, place and urgency, asks only for what is missing, and files after a
clear yes. Officers work in a dashboard, each with their own role. It uses the organisers' made-up data and is not an
official government service.

| Read | For |
|---|---|
| [README.md](README.md) | Architecture, how a complaint moves through the system, API, tests |
| [DEMO_SCRIPT.md](docs/harness/DEMO_SCRIPT.md) | The 4-minute demo: routine, sensitive and duplicate case |
| [REQUIREMENTS.md](docs/harness/REQUIREMENTS.md) | Every organiser requirement with its proof |
| [DEPLOY.md](docs/harness/DEPLOY.md) | Server settings, deploy and rollback |

The other files in `docs/` are records of earlier work. Where they disagree with this file, this file is right.

## 2. Live now

| Part | Address |
|---|---|
| Android app (APK) | [Install page](https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381), QR code in the README |
| Citizen app in a browser | https://nivaran-nanded.vercel.app |
| Officer dashboard | https://nivaran-command-centre.vercel.app |
| Server health | https://nivaran.3.105.246.159.sslip.io/api/health |
| Code (private) | https://github.com/Atharvchaskar008/Takrarsathi |

All work is on `main`; every other branch is merged into it. On 30 December the server had the new name, Takrarsathi, but both
websites on Vercel were still earlier builds with the old name, Nivaran. Calls and work-order emails are in test mode
(`notification_mode: mock`).

## 3. What is done

- [x] One chat for citizens in Marathi, Hindi and English: type, speak, send a photo, share the place.
- [x] At most three questions, the place is always asked, a summary, and nothing filed without a clear yes.
- [x] Voice: a Listen button on every message and a "Talk with me" mode. With or without a phone number.
- [x] Safety: danger check first, emergency numbers (112, Tele-MANAS 14416), sensitive cases go to a person.
- [x] Sorting by Sarvam Prism, then Gemini, then an officer. 30 types, 20 departments, duplicates linked.
- [x] Officer logins with five roles; each sees only their own work. Plain case page, map, Google Maps link.
- [x] Updates in the chat, "Is it really fixed?", reopen on "no" (at most 5 disputes per case).
- [x] Computer update calls and work-order email (simulated), "Open in Gmail" and "Send on WhatsApp".
- [x] Every AI action logged as `AI_SYSTEM`, with Langfuse traces without personal data.
- [x] Android build, two websites and server all published by GitHub and Vercel.
- [x] 1,877 backend tests. Test with 30 new complaints: 26 sorted as expected, 4 held for an officer.
- [x] Organiser requirements: all 25 are built. Real messages to phones and departments still need the owner's keys and live mode.
- [x] On your own computer the officer page opens every role, department and taluka with one click, without a password.

## 4. What is open

| Open | What it means |
|---|---|
| Android app: new build needed | The installed one hides the sign-in form below the logo and cannot send photos. Both are repaired on `main` and tried on an emulator (sign in, file, photo, recording, Talk with me). Location and a real phone are not yet tried |
| `GOOGLE_MAPS_API_KEY` missing | No area name from GPS. The "Open in Google Maps" links work without it |
| Public trace link not checked | File a case and open its Langfuse link in a private window |
| `TEST_CONTACTS` | Set on GitHub. Before live calls, check it holds only phones whose owners agreed |
| Demo video | `node 01_Source_Code/Other_Files/tests/demo_video.mjs` records it with captions. Somebody can speak over it |
| Real messages | Built and tested with stand-ins: WhatsApp or SMS and mail to the citizen, alerts to supervisors, orders to the department. They leave the server only in live mode with the keys of section 9 |
| Delay risk | A rough guide: ROC-AUC 0.63 on unseen cases |
| Not built | Videos from citizens; incoming calls (a teammate's part) |
| Known limits | The type shown before "yes" can differ from the filed type (an officer then checks). SMS or calls could repeat if saving fails before Twilio answers. Another person's name is hidden after a title or "named", not always without one. After "not fixed", the officer who closed the case cannot close it again; another officer or the district head does |
| Voice quality | Tested with computer voices only |

### Is it really repaired?

- **Everybody who reported it is asked.** When work on one case is reported as done, the linked reports are asked too. Each
  keeps its own answer. The case page and "Similar reports" show how many said yes and no.
- **An old photo is no proof.** Each photo from after a repair is compared with the saved photos, without AI
  (`services/photo_proof.py`). Copies are found when they were saved again, made smaller, darker or mirrored, not when they
  were strongly cut. A person must take a new one. A report of a department stays unproven. Migration 008 adds one column.

- **The Department drill** shows both at once. On your computer (`uv run 01_Source_Code/Other_Files/start.py`), sign in as `collector` and open
  "Department drill". Made-up departments report up to 60 repairs, some false; the real agent and rules answer. Somebody in
  the room can write one report to fool it. A drill of 40 takes about 35 seconds. It works without any key; "Let Gemini
  choose" costs credit. The server refuses it on the live system, with a database elsewhere or with real messages switched on.

- **"Check it yourself"** (under "More pages", safe on every server: nothing there writes). Change or take out a line on a copy
  of the log, and it shows the exact line where the check stops. Ask the rules again about every saved case, or change a rule
  on a copy and see which decisions follow. The seal is the code of the newest line: let a judge photograph it, and type it
  in later. Only a noted seal shows that the newest line was changed or taken out; the log alone cannot.

### Case Officer agent (switched off)

In `main`, switched off. With `CASE_OFFICER=true` one agent stays with a case after filing. It wakes when a
case is filed, the department reports work, a photo pair does not match, the deadline is close or the citizen says "not
fixed". It picks its next step from ten allowed ones, and the fixed rules in `01_Source_Code/Backend/app/agents/nodes/policy_gate.py`
check each one. It cannot close or reject a case, and protected cases only go to a person. If the AI fails or picks a
step that is refused twice, the fixed steps take over. Allowed and refused steps are both in the log.

- Without the setting nothing changes. The deploy script does not set it, so a deploy alone does not switch it on.
- A department report counts only after the agent has read it: the case stays "In Progress" for a moment.
- To play the department on your computer, from `backend`:
  `python -m scripts.department_says GRV-2026-0001-ABCD "Work done."` (it needs `WORK_ORDER_WEBHOOK_SECRET` on both sides).
- A "not fixed" by the older phone call (`voice-gather`) is noticed by the next regular check, not at once.
- Not yet tried with the real Gemini, only with stand-ins and with no key.

## 5. Get full access

No secret value is in the repository, and GitHub never shows a saved secret again.

| Service | Used for | How you get in |
|---|---|---|
| GitHub | Code, checks, keys, Android builds | Atharv: Settings, Collaborators, Add people. Then you can push, run workflows, and add or replace keys (Settings, Secrets and variables, Actions, or `gh secret set NAME`) |
| Vercel | The two websites | See below |
| AWS (EC2) | The server | Only for logs or a server rollback: Atharv adds your SSH public key to the server, or makes you an AWS user |
| Supabase | Database and photo storage | Atharv invites you: Organization, Team |
| Expo | Android builds | Not needed to build: GitHub uses Atharv's token. For build logs, Atharv moves the project into an Expo organisation and invites you |
| Sarvam, Google AI Studio, Google Cloud | Speech, AI, maps | Make your own keys, save them under the same GitHub names, then run Actions, CI & Deploy, Run workflow |
| Twilio | Login SMS and calls | Atharv invites you, or use your own account and keys |
| Langfuse | Traces | Atharv invites you: Settings, Members |
| Gmail | Work-order email | Use your own address and app password. Never share a mail password |
| Live dashboard | Officer login | Name `collector`; Atharv gives you the password. Forgotten: save a new `DEMO_OFFICER_PASSCODE` and run CI & Deploy |

**The websites and your commits.** Vercel's free plan publishes only commits made by the account owner
([Vercel docs](https://vercel.com/docs/deployments/troubleshoot-project-collaboration)). Your push still updates the
server and builds the app, but the two websites stay as they were. Choose one:

1. Open a pull request and let Atharv merge it on GitHub. Free and simplest.
2. Atharv upgrades Vercel to Pro (paid) and invites you.
3. Publish the website from your own Vercel account: one project, no settings
   ([DEPLOY.md](docs/harness/DEPLOY.md), part 4).

**If Atharv hands over ownership completely:** transfer the repository (Settings, General, Transfer ownership). Its keys
stay with it and old links redirect. Then set up the websites in your own Vercel account (option 3).

## 6. Run it on your computer

Install Git, [uv](https://docs.astral.sh/uv/) and [Node 22 or newer](https://nodejs.org). No key and no database is
needed.

    git clone https://github.com/Atharvchaskar008/Takrarsathi.git
    cd Takrarsathi
    uv run 01_Source_Code/Other_Files/start.py

- Dashboard: http://localhost:5173, press a role below the form, or name `collector`, password `takrarsathi-on-this-computer`
- App: http://localhost:8081, any made-up phone number, code `123456`
- On an Android phone in the same Wi-Fi: `uv run 01_Source_Code/Other_Files/start.py --phone`, then scan with [Expo Go](https://expo.dev/go)
- Nothing here reaches the live system. Cases vanish when you stop it.
- With `GEMINI_API_KEY` and `SARVAM_API_KEY` in a file `.env`, the real AI is used.
- Tried on Windows before its last change, never on a Mac.

## 7. Change, test, publish, go back

| To change | File |
|---|---|
| Chat steps | `01_Source_Code/Backend/app/services/chat_service.py` |
| Sentences the chat says | `01_Source_Code/Backend/app/services/chat_words.py` |
| Reading place and time | `01_Source_Code/Backend/app/services/chat_rules.py` |
| The question the AI chooses | `01_Source_Code/Backend/app/services/chat_question.py` |
| Type and danger | `01_Source_Code/Backend/app/services/sorting_service.py` |
| Officer's plain explanation | `01_Source_Code/Backend/app/services/case_brief.py` |
| Logins and roles | `01_Source_Code/Backend/app/services/officer_accounts.py`, `roles.py` |
| Update calls | `01_Source_Code/Backend/app/services/update_calls.py` |
| API addresses | `01_Source_Code/Backend/app/routers/`, `01_Source_Code/Backend/app/main.py` |
| Dashboard screens | `01_Source_Code/Frontend/admin-web/src/` |
| App screens | `01_Source_Code/Frontend/citizen-app/src/screens/` |
| Deploy and Android build | `.github/workflows/` |

```bash
cd 01_Source_Code/Backend && uv run pytest -q
cd 01_Source_Code/Frontend/admin-web && npm run build
cd 01_Source_Code/Frontend/citizen-app && npx tsc --noEmit && npm test
```

- **A push or merge into `main` changes the live system.** GitHub runs all checks first; if one fails, the server is not
  touched. Changes to documents only do not restart the server.
- Go back: `git revert -m 1 <merge commit>` on `main`, then push. To restore the previous server at once, see
  [DEPLOY.md](docs/harness/DEPLOY.md).
- Real calls and emails start only when the GitHub **variable** `NOTIFICATION_MODE` is `live` and CI & Deploy has run.

## 8. Android app

- **New build:** merge a change in `01_Source_Code/Frontend/citizen-app/` into `main`, or Actions, Android APK Build (Expo EAS), Run workflow.
  The run waits for Expo and ends with the install link. A red run means the build failed.
- **Test the sign-in on an emulator:** `node tests/android-login.mjs --adb <adb>` in `01_Source_Code/Frontend/citizen-app`. It needs a release build
  that talks to a local server; the top of the file says how.
- **Install:** open the link on the phone, tap Install. If Android warns about an unknown app: Settings, allow this
  source, go back, Install. No Expo account is needed.
- **A new Expo project of your own** signs the app with a new key, so phones must remove the old app first.
- **After a new build, update the link and the QR code** in the README:

```bash
uv run --no-project --with segno python -c "import segno; segno.make('PASTE_LINK', error='m').save('docs/images/android-qr.png', scale=8, border=4)"
```

## 9. Keys

GitHub: Settings, Secrets and variables, Actions. Never write a value in a file.

| Name | Turns on | Get it from |
|---|---|---|
| `GEMINI_API_KEY` | Photos, explanations, similar cases, backup sorting | aistudio.google.com |
| `SARVAM_API_KEY` | Listening, speaking, sorting, writing (credit is low) | dashboard.sarvam.ai |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | Update calls | console.twilio.com |
| `TWILIO_API_KEY_SID`, `TWILIO_API_KEY_SECRET`, `TWILIO_VERIFY_SERVICE_SID` | Login codes by SMS (a trial account reaches only verified numbers) | console.twilio.com |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `WORK_ORDER_EMAIL_TO` | Work-order email | myaccount.google.com/apppasswords |
| `TEST_CONTACTS` | The only numbers contacted first: `+919812345678,+919876543210`, or `everyone` | You choose |
| `TWILIO_WHATSAPP_FROM` | Updates by WhatsApp (sandbox: `+14155238886`; each phone must join it first). Without it they go by SMS | console.twilio.com |
| `SUPERVISOR_PHONES`, `SUPERVISOR_EMAILS` | Who hears of late and escalated cases. The phones must also be in `TEST_CONTACTS` | You choose |
| `WHATSAPP_GATEWAY_SECRET` | Complaints by WhatsApp, see [CHANNELS.md](docs/CHANNELS.md) | `openssl rand -hex 32` |
| `TEXTBEE_API_KEY`, `TEXTBEE_WEBHOOK_SECRET` | SMS through an own Android phone, see [CHANNELS.md](docs/CHANNELS.md) | textbee.dev, API keys; the second you choose |
| `EMAIL_INTAKE_TO` | Complaints by email: the address citizens write to, such as `name+takrar@gmail.com` | You choose |
| `LANGFUSE_PUBLIC_KEY` (`pk-lf-`), `LANGFUSE_SECRET_KEY` (`sk-lf-`) | Public trace links | cloud.langfuse.com |
| `GOOGLE_MAPS_API_KEY` | Area name from GPS | console.cloud.google.com |
| `DEMO_OFFICER_PASSCODE` | First password of `collector`, at least 16 characters | You choose |
| `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` | Server deploy | AWS |
| `EXPO_TOKEN` | Android build | expo.dev, Access tokens |

Only on the server, in its `.env`: `DATABASE_URL`, the Supabase keys, `ELEVENLABS_API_KEY`, `JWT_SECRET`,
`CITIZEN_IDENTITY_PEPPER`.

## 10. Rules that protect people and the live system

- Never commit `.env`, keys or passwords. Keep the repository private while the known limits are open.
- Never change `JWT_SECRET` or `CITIZEN_IDENTITY_PEPPER` on the live server: citizens would lose their complaints.
- Nothing is filed without a clear yes. Sensitive cases go to a person and hide identity. The AI never rejects or
  promises.
- Never show "sent" for something that was not sent.
- `NOTIFICATION_MODE` stays `mock` until Atharv says yes.
- A teammate owns the phone agent and its Twilio call code (`dispatch_custom_outreach`, `build_autonomous_call_script`,
  `/api/grievances/{id}/voice-gather`). Do not change it without that person.
- Never weaken a test or a safety rule to make something pass.

## 11. Next tasks

**First:** the seven extensions of the organisers are in both apps. Where each one is,
and how to deploy: [FOR_THE_UI.md](docs/extensions/FOR_THE_UI.md).

1. Push `main`: it deploys and builds a new APK. Install it on a phone and try voice, photo and location.
2. Add `GOOGLE_MAPS_API_KEY` and check one public trace link.
3. File up to 3 complaints marked TEST on the live site and follow one to closing.
4. Record the demo with [DEMO_SCRIPT.md](docs/harness/DEMO_SCRIPT.md).
5. Incoming calls, with the teammate. The call can use the same chat: get a token from
   `POST /api/auth/citizen/anonymous`, send `POST /api/chat` with `message_id`, `language` (`mr`, `hi`, `en`) and
   `text` or `button`, and speak the reply.
6. Your own ideas. For the dashboard design, change `01_Source_Code/Frontend/admin-web/src` freely; keep the role rules on the server, the
   "AI suggestion, not verified" mark and the "opened in Gmail / WhatsApp" wording.
