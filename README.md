<p align="center">
  <img src="01_Source_Code/Frontend/citizen-app/assets/takrarsathi-logo.png" alt="Takrarsathi logo" width="88" />
</p>

<h1 align="center">Takrarsathi · तक्रारसाथी</h1>

<p align="center">
  Report a public problem in Marathi, Hindi or English, by voice, text or photo.<br />
  In the Android app, on the website, or in WhatsApp, with a phone call if talking is easier.<br />
  AI reads it. Fixed rules and people decide. Only the citizen closes the case.
</p>

<p align="center">
  <a href="#the-seven-extensions"><img alt="Extensions: 7 of 7" src="https://img.shields.io/badge/extensions-7_of_7-F0B429" /></a>
  <a href="02_Documentation/README.md#tests-and-measurements"><img alt="Backend tests: 2,180 passed" src="https://img.shields.io/badge/backend_tests-2%2C180_passed-17663A" /></a>
  <a href="02_Documentation/README.md#run-it-on-your-computer"><img alt="Runs without keys" src="https://img.shields.io/badge/runs-without_any_key-14110D" /></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-14110D" /></a>
</p>

<p align="center">
  <a href="https://www.takraarsathi.in"><b>Citizen website</b></a> ·
  <a href="https://www.takraarsathi.in/officer/"><b>Officer dashboard</b></a> ·
  <a href="https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381"><b>Android app</b></a> ·
  <a href="02_Documentation/README.md#public-decision-traces"><b>Public Langfuse traces</b></a>
</p>

<p align="center">
  <a href="#product-tour">Product tour</a> ·
  <a href="#features">Features</a> ·
  <a href="#the-seven-extensions">Seven extensions</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#test-results">Tests</a> ·
  <a href="#safety-and-privacy">Safety</a> ·
  <a href="#known-limits">Known limits</a> ·
  <a href="#documentation">Documentation</a> ·
  <a href="#team">Team</a>
</p>

Takrarsathi is a complaint system for Nanded district in Maharashtra. It finds the responsible department, shows the citizen
what it understood before anything is filed, warns officers early, and records the reason for every decision.

<p align="center">
  <img src="02_Documentation/docs/images/home-greeting.webp" alt="The front page: the words Fly to Nanded around a window onto the 3D map, and the button Enter" width="820" />
</p>

It was built for HackFusion 4.0 (*Agentic AI for Intelligent Grievance Redressal*). It is a working prototype with the organisers'
made-up data: 30 kinds of problems, 20 departments, 16 talukas and 800 past complaints. It is not an official government service.

## Live system

| Part | Address | Sign in |
|---|---|---|
| Citizen website | [www.takraarsathi.in](https://www.takraarsathi.in) | A phone code, or **Continue without a number** |
| Officer dashboard | [www.takraarsathi.in/officer/](https://www.takraarsathi.in/officer/) | An own name and password. The team gives them to judges |
| Android app | [Install page](https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381) · [APK file](https://expo.dev/artifacts/eas/FvECEFNcjyOM4kwz9FUmgF6bqufcwOZoCp4CKJCDmwE.apk) · [QR code](02_Documentation/README.md#android-app) | Same as the website |
| Decision traces | [Five public traces](02_Documentation/README.md#public-decision-traces) · [Langfuse project](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces) | The five open without a login. The project is for its members |
| Server health | [/api/health](https://www.takraarsathi.in/api/health) | Open |

The website, the dashboard, the Android app and every other way in use **one server and one database**. A new complaint
appears on a dashboard that is already open, without a reload. "The work is done" goes back to the citizen the same way.

| For | What they get |
|---|---|
| **Citizens**, Android, web and WhatsApp | One chat. Speak, type or send a photo, with or without a phone number. Check the summary, follow the case, then accept the repair or reopen it |
| **Officers**, web dashboard | Their own complaints by urgency, the time left, the reason for every decision, similar reports and past cases. Five roles: district head, grievance officer, tahsildar, department officer, field worker |
| **District head**, web dashboard | Every department, alerts for late cases, a district map, and a decision log that shows if an entry was changed |

## Why it exists

Complaint portals are mostly forms: submit, then wait. That fails on both sides. Citizens do not know which office is
responsible, cannot write an English form, and find a complaint "closed" that nobody repaired. Officers sort by hand, get
the same problem many times, and see a missed deadline too late.

| What goes wrong today | What Takrarsathi does |
|---|---|
| English forms and unknown department names | One chat in Marathi, Hindi or English, by voice, text or photo, in the app or on WhatsApp. The organisers' list decides the department |
| The system understood something else | A summary first. Nothing is filed without a clear yes |
| AI that decides alone can hide a serious case | AI suggests, fixed rules decide. Sensitive or uncertain cases always wait for a person |
| Ten reports of one broken pipe | Similar reports are linked, never merged. Everyone keeps their own number and updates |
| Late cases are noticed too late | Alerts at half and at three quarters of the time, then the case goes one level up |
| "Closed", but not repaired | Only the citizen closes a case. "Not fixed" opens the same case again |
| Nobody can say why something was decided | Every AI step is logged with model, confidence, rule and reason, in a log that shows changes |

## Product tour

**The front page is a place, not a form.** In a browser it opens with "Fly to Nanded" and lands in a 3D Vishnupuri, around the SGGS campus
where Takrarsathi was built. Buildings, their heights and years, trees, roads, water and power lines come from open satellite and map data.
Colours, vehicles and people are drawn, and the complaints on it are samples.

| Look around, and open a pin | Every complaint shows where it stands |
|---|---|
| ![The 3D map of Vishnupuri with the SGGS college and pins for complaints](02_Documentation/docs/images/home-map.webp) | ![A sample complaint about a street light: two days left, being fixed, and the department](02_Documentation/docs/images/home-complaint.webp) |

Visitors can follow one complaint from the first word to the last yes, go through the years 2016 to 2023, and change between day and night.
A browser without 3D graphics says so, and complaints can still be sent. The Android app has a simpler start page.

**Citizens: one question at a time, large letters, and "Speak" first.**

<table>
  <tr>
    <th>1. Start</th>
    <th>2. Say it</th>
    <th>3. Check it before it is sent</th>
    <th>4. Confirm the repair, or reopen</th>
  </tr>
  <tr>
    <td><img src="02_Documentation/docs/images/app-start.png" alt="Citizen app in Marathi: a gold card greets the citizen and offers to speak, talk or send a photo; common problems below" width="200" /></td>
    <td><img src="02_Documentation/docs/images/app-tell.png" alt="Citizen app: the citizen writes that the street lights near the school are off, and the app asks whether the problem is here" width="200" /></td>
    <td><img src="02_Documentation/docs/images/app-check.png" alt="Citizen app: the summary with type, place, since when and urgency, and the buttons to file or change it" width="200" /></td>
    <td><img src="02_Documentation/docs/images/app-confirm.png" alt="Citizen app: the department says the work is done; buttons for yes and no" width="200" /></td>
  </tr>
</table>

**Officers: the next decision first.** "Today" opens with the one complaint that needs them most, beside the district map.

![Officer dashboard, Today: three complaints waiting, the most urgent one on a gold card, and the relief map of the district](02_Documentation/docs/images/officer-today.png)

| The list, one open case and the decision it needs | Every case explains its priority, its deadline and each AI step |
|---|---|
| ![Officer dashboard: complaints by urgency beside one open case and the decision it needs](02_Documentation/docs/images/officer-queue.png) | ![Officer dashboard: why this priority and deadline, and how the AI agents worked](02_Documentation/docs/images/officer-case.png) |

Both apps share one design:

| Sign | Meaning |
|---|---|
| **Gold** | It is your turn, or you are here |
| **Kilometre stone** | One complaint. Its number is the time left. Black cap: on time. Yellow: the day is near, or the citizen is asked. Red: late. Green: the citizen said yes |
| **Red "Critical" tag** | Danger, always with a word and a sign, never by colour alone |

Colours, letters and rules: [DESIGN.md](02_Documentation/DESIGN.md).

**More of the product.** Press a picture for its full size.

<table>
  <tr>
    <th>No internet: the report waits on the phone</th>
    <th>Closed in Hindi, by the citizen</th>
    <th>A field worker's own tasks</th>
  </tr>
  <tr>
    <td><a href="03_Demo/Screenshots/Citizen_4_No_Internet.png"><img src="03_Demo/Screenshots/Citizen_4_No_Internet.png" alt="Citizen app without internet: the unsent report is kept on the phone" width="250" /></a></td>
    <td><a href="03_Demo/Screenshots/Citizen_6_Closed_Hindi.png"><img src="03_Demo/Screenshots/Citizen_6_Closed_Hindi.png" alt="Citizen app in Hindi: the citizen has confirmed the repair and the case is closed" width="250" /></a></td>
    <td><a href="03_Demo/Screenshots/Officer_6_Field_Worker.png"><img src="03_Demo/Screenshots/Officer_6_Field_Worker.png" alt="Dashboard of a field worker on a phone" width="250" /></a></td>
  </tr>
</table>

All pictures: [03_Demo/Screenshots](03_Demo/Screenshots).

## Features

| For citizens | For officers | For the district |
|---|---|---|
| Marathi, Hindi and English, by voice, text or photo | Five roles, each sees only its own work | District map and view of every department |
| Android app, website and WhatsApp use the same chat | Complaints by urgency, with the time left | Alerts at half and three quarters of the time |
| Works with or without a phone number | The reason for every AI step and rule | Recurring problems found across repaired cases |
| A summary to check before anything is filed | Similar reports and past cases beside the open one | New rules take effect without a restart |
| Reports wait on the phone without internet | Linked tasks between departments | A decision log that shows if an entry was changed |
| "Not fixed" opens the same case again | Repair photos compared for time, place and copies | Late cases go one level up by themselves |
| 21 government schemes, with a helper | Live updates without a reload | Traces of the AI without personal details |

## The seven extensions

All seven are built. To see them, start the program, sign in as `collector` and open the page **Extensions**: it plays each one step by step.
Without a browser: `cd 01_Source_Code/Backend && uv run python scripts/extension_demo.py`, which ends with `7 of 7 demo checks passed.`

The code stands in [`Backend/app/extensions/`](01_Source_Code/Backend/app/extensions), the tests in [`Backend/tests/extensions/`](01_Source_Code/Backend/tests/extensions).

| Extension | What the program does | Code and tests |
|---|---|---|
| **1. Live policy and schema changes** | V2 to V4 take effect without a restart. An open case keeps its number and first day, gets the new department and deadline, and only the missing question is asked. A faulty file is refused with row and reason; the same update twice makes no second work order | `policy/`, `policy_rules.py`, `policy_link.py`<br />`test_policy.py` |
| **2. Adversarial inputs and prompt injection** | Orders inside a complaint, photo, old case or webhook are treated as words. The real problem goes on, the rights stay as they are, and the reason is logged | `security/`<br />`test_security.py`, `test_attack.py` |
| **3. Department dependencies and hand-off loops** | Linked tasks with owner, deadline and state under one case. A task waits for the one before it. A to B to A without progress stops and goes to a senior officer | `tasks/`<br />`test_tasks.py` |
| **4. Field verification and anti-spoofing** | Compares the photos before and after, their time and place. Finds copies and cut copies, says what is uncertain, and sends doubt to a person | `evidence/`<br />`test_evidence.py`, `test_photo_details.py` |
| **5. Silent citizens and poor connectivity** | Unfinished reports are kept, reminders go out, silence never closes a case. A report sent twice after a lost connection is one case | `silence/`, and `Frontend/citizen-app/src/chat/outbox*.ts`<br />`test_silence.py`, `test_chat_reminders.py` |
| **6. Recurring hotspots and root causes** | Tells many reports of one leak from separate leaks after repairs. Names cases, dates and doubts, and proposes an inspection that an officer decides | `hotspots/`<br />`test_hotspots.py` |
| **7. Reopening and escalating missed deadlines** | A dispute or a missed deadline moves the same case up one level, once for each cause, with the old deadlines kept. After the senior officer, a person is called in | `escalation/`, `clock.py`<br />`test_escalation.py` |

**Pictures of the page "Extensions".** Press one for the whole run.

<table>
  <tr>
    <td><a href="03_Demo/Screenshots/Extension_1_Live_Policy.png"><img src="02_Documentation/docs/images/extension-1.png" alt="Extension 1, Live policy: the first steps, all green" width="400" /></a><br /><b>1. Live policy</b></td>
    <td><a href="03_Demo/Screenshots/Extension_2_Prompt_Injection.png"><img src="02_Documentation/docs/images/extension-2.png" alt="Extension 2, Prompt injection: the first steps, all green" width="400" /></a><br /><b>2. Prompt injection</b></td>
  </tr>
  <tr>
    <td><a href="03_Demo/Screenshots/Extension_3_Dependencies.png"><img src="02_Documentation/docs/images/extension-3.png" alt="Extension 3, Dependencies: the first steps, all green" width="400" /></a><br /><b>3. Dependencies</b></td>
    <td><a href="03_Demo/Screenshots/Extension_4_Photo_Proof.png"><img src="02_Documentation/docs/images/extension-4.png" alt="Extension 4, Photo proof: the first steps, all green" width="400" /></a><br /><b>4. Photo proof</b></td>
  </tr>
  <tr>
    <td><a href="03_Demo/Screenshots/Extension_5_Silence_Offline.png"><img src="02_Documentation/docs/images/extension-5.png" alt="Extension 5, Silence and offline: the first steps, all green" width="400" /></a><br /><b>5. Silence and offline</b></td>
    <td><a href="03_Demo/Screenshots/Extension_6_Hotspots.png"><img src="02_Documentation/docs/images/extension-6.png" alt="Extension 6, Hotspots: the first steps, all green" width="400" /></a><br /><b>6. Hotspots</b></td>
  </tr>
  <tr>
    <td><a href="03_Demo/Screenshots/Extension_7_Escalation.png"><img src="02_Documentation/docs/images/extension-7.png" alt="Extension 7, Escalation: the first steps, all green" width="400" /></a><br /><b>7. Escalation</b></td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    say(["Citizen speaks,<br/>types or sends a photo"]) --> chat["Chat asks<br/>what is missing"]
    chat --> yes{"Citizen<br/>says yes?"}
    yes -->|no| chat
    yes -->|yes| intake["1 Intake"]
    intake --> memory["2 Memory"]
    memory --> gate{"3 Policy gate"}
    gate -->|sensitive or uncertain| person["An officer decides"]
    gate -->|routine| deadline["4 Deadline"]
    person --> deadline
    deadline --> action["5 Action<br/>work order and log"]
    action --> fixed{"Citizen:<br/>is it fixed?"}
    fixed -->|yes| closed(["Closed"])
    fixed -->|no| again["Same case opens again,<br/>one level up"]
    again --> action
```

| Step | What it does |
|---|---|
| 1. Intake | AI suggests the kind of problem. The Category Master sets department and deadline |
| 2. Memory | Finds similar past cases and recent reports of the same problem |
| 3. Policy gate | Fixed rules decide whether a person must look first |
| 4. Deadline | Rates the risk of delay and the priority, with reasons |
| 5. Action | Saves the case, writes the work order and the log, tells the citizen |

### Architecture

![Architecture of Takrarsathi](02_Documentation/Architecture_Diagram.png)

### Technology

| Part | Built with | Job |
|---|---|---|
| Citizen app, [`01_Source_Code/Frontend/citizen-app/`](01_Source_Code/Frontend/citizen-app) | Expo 58, React Native, TypeScript | Three languages, voice, photo, location, following a case |
| Officer dashboard, [`01_Source_Code/Frontend/admin-web/`](01_Source_Code/Frontend/admin-web) | React 19, Vite, Tailwind CSS, Leaflet | Complaints, decisions, delays, map and decision log, updated live |
| Front page in 3D, [`src/vishnupuri/`](01_Source_Code/Frontend/citizen-app/src/vishnupuri) | three.js, open satellite and map data | Shows visitors what happens to a complaint |
| WhatsApp gateway, [`01_Source_Code/Other_Files/whatsapp/`](01_Source_Code/Other_Files/whatsapp) | Node, Baileys | Carries messages between one linked number and the server |
| Backend, [`01_Source_Code/Backend/`](01_Source_Code/Backend) | Python 3.12, FastAPI, LangGraph | Login, rules, the five-step pipeline, all APIs |
| Database, [`01_Source_Code/Database/`](01_Source_Code/Database) | PostgreSQL with pgvector | Cases, contact details, decision log and text vectors in one place |
| Website | Vercel, one build from [`vercel.json`](01_Source_Code/Other_Files/vercel.json) | Citizens at `/`, officers at `/officer/`. Passes `/api` on to the backend |
| Reading, sorting and comparing | Sarvam Prism (danger & sorting), Sarvam-105B (chat replies), Gemini 3.5 Flash-Lite & Embedding 2 | Sorts complaints, reads photos, writes officer explanations, finds similar reports |
| Speech | Sarvam Saaras & Bulbul. Backup: Gemini, ElevenLabs and the phone's own voice | Listens and speaks in Marathi, Hindi and English |
| Traces | Langfuse | Shows what the system decided and why, without the citizen's words |

More: [full architecture, case life and data](02_Documentation/README.md#architecture) · [integrations and mock APIs](02_Documentation/README.md#integrations-and-mock-apis) · [API](02_Documentation/README.md#api)

## Quick start

You need Git, [uv](https://docs.astral.sh/uv/) and Node 22 or newer. **No database and no key is needed.**

```bash
git clone https://github.com/Hackmaass/Dranzer.git
cd Dranzer
uv run 01_Source_Code/Other_Files/start.py
```

| Open | Address | Sign in with |
|---|---|---|
| Citizen app | <http://localhost:8081> | No number, or any made-up number with code `123456` |
| Officer dashboard | <http://localhost:5173> | Name `collector`, password `takrarsathi-on-this-computer` |
| API docs | <http://localhost:8000/docs> | |

Cases are kept in memory and disappear when you stop the program. Step by step, with PostgreSQL and real AI:
[Installation_Guide.md](06_Setup_Instructions/Installation_Guide.md). Every setting:
[Environment_Configuration.md](06_Setup_Instructions/Environment_Configuration.md).

## Test results

Measured on 31 December 2026, on the folders of this repository:

| Check | Result |
|---|---|
| Backend tests | **2,180 passed**, 12 skipped (they need PostgreSQL) |
| Demo of the seven extensions | **7 of 7** |
| Citizen journeys in a real browser, three languages | **15 of 15** |
| Officer journeys in a real browser, every role | **12 of 12** |
| WhatsApp gateway | **4 of 4** |

```bash
cd 01_Source_Code/Backend
uv run pytest -q
uv run python scripts/extension_demo.py
```

35 written test cases: [Test_Cases.pdf](04_Test_Cases/Test_Cases.pdf). Data to try: [Sample_Test_Data](04_Test_Cases/Sample_Test_Data).
All measurements, also with the real AI: [Tests and measurements](02_Documentation/README.md#tests-and-measurements).

## Safety and privacy

- **People decide the serious cases.** Women's safety, child safety, threats, live wires and confidential medical cases always go to a person, and the identity is hidden.
- **Rules, not AI, decide** departments, deadlines and privacy. They come from the Category Master.
- **Nothing is filed without a clear yes**, and no complaint is rejected automatically.
- **Personal details stay apart.** Phone numbers, emails and stated names are removed from the text before an AI reads it.
- **The decision log shows changes.** Every entry holds the SHA-256 hash of the one before it.

More: [the full safety section](02_Documentation/README.md#safety-and-privacy), also what happens when a service fails.

## Known limits

All seven extensions are complete. What is open, or needs outside credentials:

- Departments are made up. No real department receives a work order.
- Calls and messages need keys and `NOTIFICATION_MODE=live`, and reach only the numbers that `TEST_CONTACTS` allows. Without keys they are recorded as simulated.
- Complaints by WhatsApp were tried with real messages on a test server. "Call me" and SMS through textbee were tested without a real phone so far.
- WhatsApp works only while the gateway runs on the team's computer, and WhatsApp can block a number that uses an unofficial program.
- Speech was tested with computer-made voices, not yet with real people. The Android app was tested on an emulator; voice, photo and
  location still need a check on real phones.
- The Android build linked above contains a repair for the keyboard, which used to cover the text box of the chat. It still has to be
  checked on a real phone.
- Personal details are removed from text only. A voice recording or photo reaches the AI services with everything that
  can be heard or seen in it, and the name of a third person in free text is not always redacted.
- A citizen can always say "not fixed", and the same case opens again. From the fifth time on, a person is asked to step in each time.
- The backend runs as one process on one server.

## Repository

| Folder | What is in it |
|---|---|
| [01_Source_Code](01_Source_Code) | [Frontend](01_Source_Code/Frontend), [Backend](01_Source_Code/Backend), [Database](01_Source_Code/Database) and [Other_Files](01_Source_Code/Other_Files): data, WhatsApp gateway, containers, start script |
| [02_Documentation](02_Documentation) | Technical README, project overview, architecture diagram, all guides |
| [03_Demo](03_Demo) | Screenshots of both apps and of each extension |
| [04_Test_Cases](04_Test_Cases) | Test cases and sample data |
| [05_Presentation](05_Presentation) | Slides |
| [06_Setup_Instructions](06_Setup_Instructions) | Installation, Python packages, environment variables |

## Documentation

| Document | What it is for |
|---|---|
| [Technical README](02_Documentation/README.md) | Every part in detail: architecture, API, integrations, settings, Android |
| [Project_Overview.pdf](02_Documentation/Project_Overview.pdf) | The project in three pages |
| [Project_Presentation.pptx](05_Presentation/Project_Presentation.pptx) | The slides |
| [Installation_Guide.md](06_Setup_Instructions/Installation_Guide.md) | Install and run |
| [Environment_Configuration.md](06_Setup_Instructions/Environment_Configuration.md) | Every setting, and which outside service needs a key |
| [REQUIREMENTS.md](02_Documentation/docs/harness/REQUIREMENTS.md) | Every requirement of the organisers with its proof |

## Team

**Team Dranzer**, HackFusion 4.0: Atharv Chaskar, Omkar Rane, Prathamesh Patil and Nikhil Awadhwal.

Licence: [MIT](LICENSE).
