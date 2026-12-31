<p align="center">
  <img src="../01_Source_Code/Frontend/citizen-app/assets/takrarsathi-logo.png" alt="Takrarsathi logo" width="88" />
</p>

<h1 align="center">Takrarsathi · तक्रारसाथी</h1>

<p align="center">
  Report a public problem in Marathi, Hindi or English, by voice, text or photo.<br />
  In the Android app, on the website, or in WhatsApp, with a phone call if talking is easier.<br />
  AI reads it. Fixed rules and people decide. Only the citizen closes the case.
</p>

<p align="center">
  <a href="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/ci-cd.yml"><img alt="CI and deploy status" src="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/ci-cd.yml/badge.svg?branch=main" /></a>
  <a href="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/android-eas.yml"><img alt="Android build status" src="https://github.com/Atharvchaskar008/Takrarsathi/actions/workflows/android-eas.yml/badge.svg?branch=main" /></a>
  <a href="../LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-14110D" /></a>
</p>

<p align="center">
  <a href="https://www.takraarsathi.in"><b>Citizen website</b></a> ·
  <a href="https://www.takraarsathi.in/officer/"><b>Officer dashboard</b></a> ·
  <a href="https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381"><b>Android app</b></a> ·
  <a href="#public-decision-traces"><b>Public Langfuse traces</b></a>
</p>

<p align="center">
  <a href="#ways-to-complain">Ways to complain</a> ·
  <a href="#the-interface">Interface</a> ·
  <a href="#the-problem-and-our-approach">Approach</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#safety-and-privacy">Safety</a> ·
  <a href="#integrations-and-mock-apis">Integrations</a> ·
  <a href="#run-it-on-your-computer">Run it</a> ·
  <a href="#android-app">Android</a> ·
  <a href="#api">API</a> ·
  <a href="#tests-and-measurements">Tests</a> ·
  <a href="#deploy-and-operate">Deploy</a> ·
  <a href="#documents">Documents</a>
</p>

Takrarsathi is a complaint system for Nanded district in Maharashtra. It finds the responsible department, shows the citizen
what it understood before anything is filed, warns officers early, and records the reason for every decision.

<p align="center">
  <img src="docs/images/home-greeting.webp" alt="The front page: the words Fly to Nanded around a window onto the 3D map, and the button Enter" width="820" />
</p>

It was built for HackFusion 4.0 (*Agentic AI for Intelligent Grievance Redressal*). It is a working prototype that uses
the organisers' made-up data: 30 kinds of problems, 20 departments and 16 talukas. It is not an official government service.

> **For the evaluators.** This repository holds the project in the folder structure of the HackFusion 4.0 submission.
> [Installation guide](../06_Setup_Instructions/Installation_Guide.md) ·
> [Environment variables](../06_Setup_Instructions/Environment_Configuration.md) ·
> [The seven extensions](#the-seven-extensions) ·
> [Test cases](../04_Test_Cases/Test_Cases.pdf) ·
> [What is incomplete or needs keys](#known-limits)

## Live system

| Part | Address | Sign in |
|---|---|---|
| Citizen website | [www.takraarsathi.in](https://www.takraarsathi.in) | A phone code, or **Continue without a number** |
| Officer dashboard | [www.takraarsathi.in/officer/](https://www.takraarsathi.in/officer/) | An own name and password. The team gives them to judges |
| Android app | [Install page](https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381) · [APK file](https://expo.dev/artifacts/eas/FvECEFNcjyOM4kwz9FUmgF6bqufcwOZoCp4CKJCDmwE.apk) · [QR code](#android-app) | Same as the website |
| Decision traces | [Five public traces](#public-decision-traces) · [Langfuse project](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces) | The five open without a login. The project is for its members |
| Server health | [/api/health](https://www.takraarsathi.in/api/health) | Open |

The website, the dashboard, the Android app and every other way in use **one server and one database**. A new complaint
appears on a dashboard that is already open, without a reload. "The work is done" goes back to the citizen the same way.

| For | What they get |
|---|---|
| **Citizens**, Android, web and WhatsApp | One chat. Speak, type or send a photo, with or without a phone number. Check the summary, follow the case, then accept the repair or reopen it |
| **Officers**, web dashboard | Their own complaints by urgency, the time left, the reason for every decision, similar reports and past cases. Five roles: district head, grievance officer, tahsildar, department officer, field worker |
| **District head**, web dashboard | Every department, alerts for late cases, a district map, and a decision log that shows if an entry was changed |

## Ways to complain

Every way in leads to the same chat. The same questions are asked, the same rules decide, and nothing is filed without a
clear yes. Where there are no buttons, the choices become a numbered list.

| Way in | How it works | Who it answers |
|---|---|---|
| **Android app** and **website** | Speak, type, send a photo or share the place | Everyone |
| **WhatsApp** | Write to the linked number. Text, voice messages, photos and locations are read | The people whom the team lists |
| **"Call me" on WhatsApp** | Write `कॉल` or `call`. The phone rings, and the voice goes on with the same complaint. The number of the complaint also comes on WhatsApp | The team's own numbers |
| **SMS** | The same chat by SMS, through [textbee](https://github.com/textbee/textbee) (an own Android phone and its SIM) or Twilio | The team's own numbers, once a key is set |
| **Phone call to our number** | A voice asks, the citizen speaks or presses keys | Needs a Twilio number |
| **Email** | Write to the address, get the questions back as answers | Once an address is set |

```mermaid
flowchart LR
    app["Android app<br/>and website"] --> chat
    wa["WhatsApp"] --> chat["One chat<br/>asks what is missing"]
    wa -->|"writes: call"| ring["We ring back<br/>the same complaint by voice"]
    ring --> chat
    sms["SMS"] --> chat
    mail["Email"] --> chat
    chat --> yes{"The citizen<br/>says yes?"}
    yes -->|no| chat
    yes -->|yes| filed["Filed: number and deadline<br/>officers see it at once"]
    filed --> news["News goes back the way<br/>the citizen last wrote"]
```

- WhatsApp, SMS and "Call me" use the account of the phone number, the same as in the app. A person who calls our number, or writes
  an email, is treated as not checked, because a caller's number and a sender can be faked.
- News of a private case is never sent by itself.
- WhatsApp is connected through [Baileys](https://github.com/WhiskeySockets/Baileys), a small program in [`01_Source_Code/Other_Files/whatsapp/`](../01_Source_Code/Other_Files/whatsapp) that runs on one
  computer. **It is not an official WhatsApp service**, and it answers only the people on its list.

Setup of each way, limits and prices: [CHANNELS.md](docs/CHANNELS.md).

## The interface

**The front page is a place, not a form.** In a browser it opens with "Fly to Nanded" and lands in a 3D Vishnupuri, around the SGGS campus
where Takrarsathi was built. Buildings, their heights and years, trees, roads, water and power lines come from open satellite and map data.
Colours, vehicles and people are drawn, and the complaints on it are samples.

| Look around, and open a pin | Every complaint shows where it stands |
|---|---|
| ![The 3D map of Vishnupuri with the SGGS college and pins for complaints](docs/images/home-map.webp) | ![A sample complaint about a street light: two days left, being fixed, and the department](docs/images/home-complaint.webp) |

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
    <td><img src="docs/images/app-start.png" alt="Citizen app in Marathi: a gold card greets the citizen and offers to speak, talk or send a photo; common problems below" width="200" /></td>
    <td><img src="docs/images/app-tell.png" alt="Citizen app: the citizen writes that the street lights near the school are off, and the app asks whether the problem is here" width="200" /></td>
    <td><img src="docs/images/app-check.png" alt="Citizen app: the summary with type, place, since when and urgency, and the buttons to file or change it" width="200" /></td>
    <td><img src="docs/images/app-confirm.png" alt="Citizen app: the department says the work is done; buttons for yes and no" width="200" /></td>
  </tr>
</table>

**Officers: the next decision first.** "Today" opens with the one complaint that needs them most, beside the district map.

![Officer dashboard, Today: three complaints waiting, the most urgent one on a gold card, and the relief map of the district](docs/images/officer-today.png)

| The list, one open case and the decision it needs | Every case explains its priority, its deadline and each AI step |
|---|---|
| ![Officer dashboard: complaints by urgency beside one open case and the decision it needs](docs/images/officer-queue.png) | ![Officer dashboard: why this priority and deadline, and how the AI agents worked](docs/images/officer-case.png) |

Both apps share one design:

| Sign | Meaning |
|---|---|
| **Gold** | It is your turn, or you are here |
| **Kilometre stone** | One complaint. Its number is the time left. Black cap: on time. Yellow: the day is near, or the citizen is asked. Red: late. Green: the citizen said yes |
| **Red "Critical" tag** | Danger, always with a word and a sign, never by colour alone |

Colours, letters and rules: [DESIGN.md](DESIGN.md).

## Government schemes

The website and the Android app have a place for government schemes (सरकारी योजना): 21 schemes for farming, work, home, health, pensions and study.

- **Facts** stand in [`01_Source_Code/Other_Files/data/schemes.json`](../01_Source_Code/Other_Files/data/schemes.json) in Marathi, Hindi and English. Each names the official page it comes from (Nanded district,
  Maharashtra Social Justice Department, PM-KISAN) and was checked on 31 December 2026.
- **Fixed rules decide** what may fit. The answers of a person stay on the device and are not saved on the server.
- **The helper** is an agent with four read-only tools. It is told how the schemes fit, never the answers of the person. An answer with a number that
  is not in the facts, a promise or a link is refused; without a model the stored facts answer.
- **The watcher** reads the official pages every 6 hours (`SCHEME_WATCH_HOURS`, 0 turns it off). A changed page puts a note on its scheme and a new scheme
  appears with its official name and link. It never rewrites a fact: a person checks `01_Source_Code/Other_Files/data/schemes.json` and its `checked_on`.
- **Limits.** myScheme refuses programs, so it is not read. The PM-KISAN page has counters that change all the time, so it is not watched.

## The problem and our approach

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

The seven later extensions of the organisers are built too: changing rules by version, attacks on the AI, one complaint for
several offices, checking repair photos, silent citizens and offline phones, places that break again, and passing late work
up. Where each one is on the screen: [FOR_THE_UI.md](docs/extensions/FOR_THE_UI.md).

## The seven extensions

All seven are built. To see them, start the program, sign in as `collector` and open the page **Extensions**: it plays each one step by step.
Without a browser: `cd 01_Source_Code/Backend && uv run python scripts/extension_demo.py`, which ends with `7 of 7 demo checks passed.`

| # | Extension | What the program does | Code in `Backend/app/extensions/` | Tests in `Backend/tests/extensions/` | Picture |
|---|---|---|---|---|---|
| 1 | Live policy and schema changes | V2 to V4 take effect without a restart. An open case keeps its number and first day, gets the new department and deadline, and only the missing question is asked. A faulty file is refused with row and reason; the same update twice makes no second work order | `policy/`, `policy_rules.py`, `policy_link.py` | `test_policy.py` | [1](../03_Demo/Screenshots/Extension_1_Live_Policy.png) |
| 2 | Adversarial inputs and prompt injection | Orders inside a complaint, photo, old case or webhook are treated as words. The real problem goes on, the rights stay as they are, and the reason is logged | `security/` | `test_security.py`, `test_attack.py` | [2](../03_Demo/Screenshots/Extension_2_Prompt_Injection.png) |
| 3 | Department dependencies and hand-off loops | Linked tasks with owner, deadline and state under one case. A task waits for the one before it. A to B to A without progress stops and goes to a senior officer | `tasks/` | `test_tasks.py` | [3](../03_Demo/Screenshots/Extension_3_Dependencies.png) |
| 4 | Field verification and anti-spoofing | Compares the photos before and after, their time and place. Finds copies and cut copies, says what is uncertain, and sends doubt to a person | `evidence/` | `test_evidence.py`, `test_photo_details.py` | [4](../03_Demo/Screenshots/Extension_4_Photo_Proof.png) |
| 5 | Silent citizens and poor connectivity | Unfinished reports are kept, reminders go out, silence never closes a case. A report sent twice after a lost connection is one case | `silence/`, and `Frontend/citizen-app/src/chat/outbox*.ts` | `test_silence.py`, `test_chat_reminders.py` | [5](../03_Demo/Screenshots/Extension_5_Silence_Offline.png) |
| 6 | Recurring hotspots and root causes | Tells many reports of one leak from separate leaks after repairs. Names cases, dates and doubts, and proposes an inspection that an officer decides | `hotspots/` | `test_hotspots.py` | [6](../03_Demo/Screenshots/Extension_6_Hotspots.png) |
| 7 | Reopening and escalating missed deadlines | A dispute or a missed deadline moves the same case up one level, once for each cause, with the old deadlines kept. After the senior officer, a person is called in | `escalation/`, `clock.py` | `test_escalation.py` | [7](../03_Demo/Screenshots/Extension_7_Escalation.png) |

## Architecture

![Architecture of Takrarsathi](Architecture_Diagram.png)

### The system

```mermaid
flowchart LR
    citizen(["Citizen"]) --> app["Citizen app<br/>Android and web"]
    citizen --> ways["WhatsApp, SMS,<br/>phone call, email"]
    officer(["Officer"]) --> dash["Officer dashboard<br/>web, /officer/"]

    subgraph server["Backend: AWS EC2, Docker Compose"]
        direction TB
        caddy["Caddy<br/>HTTPS"] --> api["FastAPI<br/>login, access, limits"]
        api --> pipeline["Five-step pipeline<br/>LangGraph"]
        pipeline --> rules["Fixed rules<br/>routing, policy, case life"]
        watch["Every 5 minutes<br/>late cases, unsent orders"] --> rules
    end

    subgraph data["Supabase"]
        direction TB
        pg[("PostgreSQL<br/>with pgvector")]
        photos[("Private photo<br/>storage")]
    end

    subgraph outside["Outside services, each optional"]
        direction TB
        gemini["Gemini<br/>reads, compares"] ~~~ langfuse["Langfuse<br/>decision traces"]
        langfuse ~~~ mail["Gmail<br/>email"]
        speech["Sarvam, ElevenLabs<br/>speech"] ~~~ dept["Departments<br/>signed webhooks"]
        dept ~~~ twilio["Twilio, textbee<br/>login codes, calls, SMS"]
    end

    app -->|HTTPS| server
    ways -->|the same chat| server
    dash -->|HTTPS, live updates| server
    server --> data
    server --> outside
```

| Part | Built with | Job |
|---|---|---|
| Citizen app, [`01_Source_Code/Frontend/citizen-app/`](../01_Source_Code/Frontend/citizen-app) | Expo 58, React Native, TypeScript | Three languages, voice, photo, location, following a case |
| Officer dashboard, [`01_Source_Code/Frontend/admin-web/`](../01_Source_Code/Frontend/admin-web) | React 19, Vite, Tailwind CSS, Leaflet | Complaints, decisions, delays, map and decision log, updated live |
| Front page in 3D, [`src/vishnupuri/`](../01_Source_Code/Frontend/citizen-app/src/vishnupuri) | three.js, open satellite and map data | Shows visitors what happens to a complaint |
| WhatsApp gateway, [`01_Source_Code/Other_Files/whatsapp/`](../01_Source_Code/Other_Files/whatsapp) | Node, Baileys | Carries messages between one linked number and the server |
| Backend, [`01_Source_Code/Backend/`](../01_Source_Code/Backend) | Python 3.12, FastAPI, LangGraph | Login, rules, the five-step pipeline, all APIs |
| Database, [`01_Source_Code/Database/`](../01_Source_Code/Database) | PostgreSQL with pgvector | Cases, contact details, decision log and text vectors in one place |
| Website | Vercel, one build from [`vercel.json`](../01_Source_Code/Other_Files/vercel.json) | Citizens at `/`, officers at `/officer/`. Passes `/api` on to the backend |
| Reading, sorting and comparing | Sarvam Prism (danger & sorting), Sarvam-105B (chat replies), Gemini 3.5 Flash-Lite & Embedding 2 | Sorts complaints, reads photos, writes officer explanations, finds similar reports |
| Speech | Sarvam Saaras & Bulbul. Backup: Gemini, ElevenLabs and the phone's own voice | Listens and speaks in Marathi, Hindi and English |
| Traces | Langfuse | Shows what the system decided and why, without the citizen's words |

### From report to closed case

```mermaid
sequenceDiagram
    actor C as Citizen
    participant A as Citizen app
    participant B as Backend
    participant AI as Sarvam and Gemini
    participant D as Department
    actor O as Officer

    C->>A: Speaks, types or adds a photo
    A->>B: Ask for a draft
    B->>AI: Speech to text, then meaning
    AI-->>B: Category, place, summary
    B-->>A: Signed draft, nothing filed yet
    A->>C: Is this right?
    C->>A: Yes, send it
    A->>B: File the complaint
    B->>B: Five steps, saved together
    B-->>A: Case number and deadline
    alt Routine case
        B->>D: Work order
        D-->>B: Work is done
    else A person must look first
        B->>O: Waits in the officer's list
        O->>B: Starts the work, later marks it done
    end
    B-->>C: Is it really fixed?
    alt Yes
        C->>B: Confirm: the case is closed
    else No
        C->>B: Dispute: the same case reopens
    end
```

### The five steps

LangGraph runs the steps in a fixed order. No model can skip one.

| Step | What it does | Who decides |
|---|---|---|
| 1 Intake | Loads the category, department and deadline. Hides the exact place when needed | Category Master |
| 2 RAG | Finds up to five similar past cases as evidence, and recent reports of the same problem. Private cases skip this step | Vectors and place rules suggest, an officer confirms |
| 3 Policy | Decides whether a person must look first | Fixed rules |
| 4 Decision | Sets the deadline, the delay risk and the priority with its reasons | Category Master and past delays |
| 5 Action | Saves the case, sends the work order, writes the decision log, tells the citizen | Fixed rules. Gemini only writes the explanation |

The policy step asks four questions, in this order:

```mermaid
flowchart TD
    start(["Citizen confirmed the draft"]) --> q1{"Sensitive, private,<br/>danger or bribery?"}
    q1 -->|yes| review["In Review<br/>an officer decides"]
    q1 -->|no| q2{"Only a question about<br/>which department?"}
    q2 -->|yes| answer["Auto-Resolved<br/>answer from the directory"]
    q2 -->|no| q3{"Confidence<br/>at least 0.85?"}
    q3 -->|no| review
    q3 -->|yes| q4{"Same problem<br/>already reported?"}
    q4 -->|yes| review
    q4 -->|no| work["In Progress<br/>work order goes out"]
```

High AI confidence alone is never enough. The confidence is held at 0.60 or lower, so an officer looks, when:

- the server has no Gemini reading of the final text;
- the citizen's own words do not fit the category;
- the fixed rules clearly point to another category;
- the text tries to give orders to the AI.

### The life of a case

```mermaid
stateDiagram-v2
    state "In Review" as Review
    state "In Progress" as Progress
    state "Auto-Resolved" as Auto
    [*] --> Review: a person must look
    [*] --> Progress: routine work
    [*] --> Auto: simple question
    Review --> Progress: officer starts the work
    Progress --> Resolved: work reported as done
    Resolved --> Closed: citizen confirms
    Auto --> Closed: citizen accepts
    Resolved --> Disputed: citizen disagrees
    Auto --> Disputed: citizen disagrees
    Closed --> Disputed: citizen reopens
    Disputed --> Progress: officer restarts the work
```

An officer can also mark a case as Escalated. Nobody except the citizen can close one. After "not fixed", the officer who
reported the repair cannot do so again: another officer or the district head must.

### The data

```mermaid
erDiagram
    departments ||--o{ categories : "is responsible for"
    categories ||--o{ grievances : "sets the rules for"
    departments ||--o{ grievances : "works on"
    categories ||--o{ historical_grievances : "groups"
    citizen_vault |o--o{ grievances : "contact details, by alias"
    duplicate_groups |o--o{ grievances : "links similar reports"
    grievances ||--o{ work_orders : "sends"
    grievances ||--o{ audit_logs : "records"
    grievances ||--o{ notifications_outbox : "informs"
    grievances ||--o{ media_attachments : "shows"
    grievances ||--o{ supervisor_alerts : "warns"
```

The **Category Master** (`categories`) is the only source for departments, deadlines and privacy rules. Changing a rule
means changing data, not code. Three smaller tables are not shown: `citizen_accounts` (phone login, stores only a keyed
hash of the number), `submission_keys` (stops double filing) and `schema_migrations`. Details: [docs/architecture.md](docs/architecture.md).

### Why it is built this way

| Decision | Reason | Cost |
|---|---|---|
| AI suggests, fixed rules decide | A wrong or tricked model cannot close or hide a case, or skip a safety check | More cases wait for an officer |
| Records and vectors share one PostgreSQL | No second database to keep in step; a case is saved completely or not at all | Search and records share the same resources |
| One backend process | Live events and limits stay simple and exact | Growing beyond one process first needs a shared store such as Redis |
| Runs without a database or any key | A new developer starts in minutes; tests need no network | Two ways to store data, so the tests run on both |

### Public decision traces

Five cases from the live server, 30 December 2026. Each link opens in Langfuse **without a login** and shows the five steps,
their times and the rule that decided:

| Trace | Department | What the system did | Rule |
|---|---|---|---|
| [GRV-2026-0043](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces/4ba8fe1a16f2f4cdbb1fc9dd33068b81?observation=be9ad78b48a0a743) | Public Works | **Held for an officer**: the same problem was already reported | `DUPLICATE_CLUSTER_ALERT` |
| [GRV-2026-0042](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces/8d0278a3de2ed52aae330d6885397a05?observation=9b4515fed843774b) | Sanitation | Work order made, delay alert raised to "escalated" | `AUTO_WORKFLOW_APPROVED` |
| [GRV-2026-0041](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces/8d101b14c769ee77b295deec7f5dbb74?observation=d5f8c2838ac76d59) | Sanitation | Work order made, marked as at risk of being late | `AUTO_WORKFLOW_APPROVED` |
| [GRV-2026-0040](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces/569f5b165a83392c473da7fc3970ddfc?observation=d0fa151a251c6ba3) | Public Works | Work order made | `AUTO_WORKFLOW_APPROVED` |
| [GRV-2026-0039](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces/c4eed35bbe691e3ba8c805879063046e?observation=91e1865ff960fa7d) | Water Supply | Work order made | `AUTO_WORKFLOW_APPROVED` |

A trace holds case number, department, status, rule and times. The citizen's words, name and phone number are not sent. Work orders are
simulated, because the departments are made up. A new public case gets its own link on its case page ("Why and history").

## Safety and privacy

**Rules that never change**

1. Sensitive cases, such as women's safety, children, threats and live wires, always go to a person, and the citizen's
   identity is hidden. A complaint about bribery waits for the district supervisor.
2. Departments, deadlines and privacy rules come from the Category Master, never from code or AI.
3. Nothing is filed until the citizen confirms, and no complaint is ever rejected automatically.
4. Only the citizen closes a case. A dispute reopens the same case.
5. Similar reports are linked, never merged or deleted. Everyone keeps their own case number.
6. The system answers only one kind of question by itself: which department does this work, and how long may it take.
7. AI results are shown as suggestions, and anything simulated says so.

**How the system protects people**

| Area | Protection | Code in `01_Source_Code/Backend/app/` |
|---|---|---|
| Sign-in | Citizens use a phone code or no number at all. Each officer has an own name and password; the session lasts 8 hours and can be ended at once | `services/officer_accounts.py`, `security.py`, `services/otp_service.py` |
| Access | Five roles. Lists, search, photos, live events and the assistant show an officer only the own cases | `services/roles.py`, `services/access.py`, `services/holds.py` |
| Contact details | Stored in a separate table. Officers' lists show an alias | `db.py` |
| Personal details in the text | Phone numbers, emails, ID numbers and stated names are removed from the text before Gemini reads it, and before it is compared or traced | `security.py` |
| Place | Private and anonymous reports keep only the centre of the taluka, not the exact point | `services/geo_service.py` |
| Photos | Saved again without hidden location data, in private storage | `services/media_service.py` |
| Other ways in | WhatsApp needs a shared secret; calls, SMS and textbee are checked by signature. SMS of unknown numbers is dropped and not stored | `extensions/channels/` |
| Messages | None for private cases, because someone else may see the phone | `services/notification_service.py` |
| Decision log | Every entry contains the SHA-256 hash of the one before it, so a changed entry shows | `services/audit_service.py` |
| Tricks against the AI | Citizens' text is marked as data. The officers' assistant never reads it | `services/gemini_service.py`, `services/command_assistant.py` |
| Traces | Only listed fields leave the server. Private cases get no public link | `services/observability.py` |
| Start-up | A live server refuses weak secrets, test login codes and a missing database | `config.py` |

GitHub also scans the whole history for secrets before every deploy.

### When something fails

| Problem | What happens |
|---|---|
| Gemini is slow or down | Fixed rules suggest a category and an officer decides. All AI calls for one complaint share 25 seconds |
| Sarvam is down or has no credit | Gemini listens. ElevenLabs reads Hindi and English; the phone's own voice reads the rest |
| A service fails three times in a row | It is skipped for 30 seconds, so nobody waits for it |
| The same complaint is sent twice on a weak network | The first case number comes back. There is no second case |
| The database is away | The app is told to try again (HTTP 503). Nothing is half saved |
| A department system does not answer | Three tries, then officers see the failure and can send it again. A restart does not lose an order |

## Integrations and mock APIs

| Part | Real when | Otherwise |
|---|---|---|
| Reading text, photos and voice | `GEMINI_API_KEY` is set | Fixed rules suggest, an officer decides |
| Marathi, Hindi and English speech | `SARVAM_API_KEY` is set | Gemini listens, the phone's own voice speaks |
| Phone login | Twilio Verify keys are set | People continue without a number |
| Department work orders | `WORK_ORDER_WEBHOOK_URL` and its secret are set | Recorded as `SIMULATED_SENT` |
| Updates to citizens by WhatsApp, else SMS, and by email | `NOTIFICATION_MODE=live` and the Twilio or Gmail keys. WhatsApp also needs `TWILIO_WHATSAPP_FROM` | Shown in the chat; the message is recorded as simulated |
| Complaints by WhatsApp | `WHATSAPP_GATEWAY_SECRET` is set and the gateway runs | The app and the website |
| "Call me", complaints by call | `NOTIFICATION_MODE=live` and the Twilio call keys | The chat says that a call is not possible, and goes on in writing |
| SMS in and out | `TEXTBEE_API_KEY` and `TEXTBEE_WEBHOOK_SECRET`, else the Twilio keys | The app and the website |
| Complaints by email | `EMAIL_INTAKE_TO` and the Gmail keys | The app and the website |
| "Send on WhatsApp", "Open in Gmail" | Always: the officer sees the prepared message and sends it | |
| Update calls (Twilio + Sarvam) | `NOTIFICATION_MODE=live` and the Twilio call keys | Recorded as `SIMULATED_SENT` |
| Alerts to supervisors | `NOTIFICATION_MODE=live`, `SUPERVISOR_PHONES`, `SUPERVISOR_EMAILS` | Shown on the dashboard |
| Work-order email (Gmail) | `NOTIFICATION_MODE=live`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, and `WORK_ORDER_EMAIL_TO` | Recorded as `SIMULATED_SENT` |
| Area name from GPS | `GOOGLE_MAPS_API_KEY` is set | Taluka/landmark only ("Open in Google Maps" still works) |
| Decision traces | Langfuse keys are set | Local trace numbers only |

`GET /api/health` shows which services are on. Calls and phone messages reach only the numbers in `TEST_CONTACTS`, only a
number that was checked with a code, and never a private case. The departments, contacts and 800 past complaints are the organisers'
made-up data, so every department has a mock address such as `MOCK-WEBHOOK-D002`.

<details>
<summary><b>Department webhook: message, signature and answer</b></summary>

**Takrarsathi sends** a work order as `POST` to `WORK_ORDER_WEBHOOK_URL`:

```http
Content-Type: application/json
Idempotency-Key: <the work_order_id below>
X-Nivaran-Timestamp: 1798296615
X-Nivaran-Signature: <HMAC-SHA256 of "timestamp.body", as hex>
```

```json
{
  "work_order_id": "4fefd24e-c5b4-4102-bcc0-4045989f9210",
  "grievance_id": "GRV-2026-0004",
  "department_id": "D002",
  "department_name": "Water Supply Department",
  "mock_webhook_id": "MOCK-WEBHOOK-D002",
  "category_id": "C003",
  "priority": "HIGH",
  "broad_location_taluka": "Nanded",
  "broad_location_locality": "CIDCO",
  "policy_gate_reason": "AUTO_WORKFLOW_APPROVED (C003): Non-sensitive category, …",
  "sla_alert_status": "NONE",
  "notes": "Routed by Takrarsathi.",
  "is_real_contact": false
}
```

A repeated delivery has the same `Idempotency-Key`. Any 2xx answer means received.

**The department answers** when the work is done, signed with the same secret:

```python
import hashlib, hmac, time
import httpx

body = b'{"summary": "Pipe joint replaced and tested."}'
timestamp = str(int(time.time()))
signature = hmac.new(SECRET.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()

httpx.post(
    f"{API}/api/webhooks/work-orders/{work_order_id}/complete",
    content=body,
    headers={
        "Content-Type": "application/json",
        "X-Nivaran-Timestamp": timestamp,
        "X-Nivaran-Signature": signature,
    },
)
# {"grievance_id": "GRV-2026-0004", "status": "Resolved", "repeated": false}
```

The message can also hold `"photo"`: a JPEG, PNG or WebP of the repair in base64. A photo that was used before, for example
the one from before the repair, does not count as proof: the case stays open and an officer is told.

A wrong signature, or one older than five minutes, gets a 403. The citizen still has to confirm before the case closes.
For a sensitive or reopened case, an officer checks the report first.

</details>

## Run it on your computer

You need Git, [uv](https://docs.astral.sh/uv/) and Node 22 or newer. **No database and no keys are needed.**

**Fastest way (one command — Windows or Mac):**

```bash
git clone https://github.com/Hackmaass/Dranzer.git
cd Dranzer
uv run 01_Source_Code/Other_Files/start.py
```

Add `--phone` to test the citizen app directly on an Android phone on the same Wi-Fi with [Expo Go](https://expo.dev/go):

```bash
uv run 01_Source_Code/Other_Files/start.py --phone
```

| What | Address | Sign in with |
|---|---|---|
| Officer dashboard | <http://localhost:5173> | Name `collector`, password `takrarsathi-on-this-computer` (other roles are created on the page **Logins**) |
| Citizen app (browser) | <http://localhost:8081> | No number, or any made-up number with code `123456` |
| API docs | <http://localhost:8000/docs> | |

Cases are kept in memory and disappear when you stop `start.py`.

<details>
<summary><b>Start the three parts separately</b></summary>

Create a `.env` file in `01_Source_Code/` (never commit it):

```ini
APP_ENV=development
JWT_SECRET=any-long-random-text
CITIZEN_IDENTITY_PEPPER=another-long-random-text
DEMO_OFFICER_PASSCODE=choose-a-first-password
CITIZEN_OTP_PROVIDER=mock
DEV_CITIZEN_MOCK_OTP=123456

# Optional: real AI and speech
GEMINI_API_KEY=
SARVAM_API_KEY=
```

```bash
cd 01_Source_Code/Backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
```

```bash
cd 01_Source_Code/Frontend/admin-web && npm ci && npm run dev
```

```bash
cd 01_Source_Code/Frontend/citizen-app && npm ci && EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo start --web
```

> [!WARNING]
> Without `EXPO_PUBLIC_API_URL`, the citizen app sends its complaints to the **live server**. In PowerShell, first run
> `$env:EXPO_PUBLIC_API_URL="http://localhost:8000"`, then the rest of the line without that part.

`docker compose -f 01_Source_Code/Other_Files/docker-compose.yml up -d --build` starts the backend and the dashboard together.

</details>

## Android app

The citizen app is built with **Expo SDK 58**, **React Native**, and **TypeScript** (`01_Source_Code/Frontend/citizen-app/`).

| Setting | Value |
|---|---|
| Android package | `com.nivaran.citizen` (`versionCode: 2`, app version `2.0.0`) |
| Permissions | `RECORD_AUDIO`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `CAMERA` |
| Expo plugins | `expo-audio`, `expo-secure-store`, `expo-asset` |
| Expo project | [`@atharvchaskar333s-team/nivaran-citizen`](https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds) (the `preview` profile builds an **APK**) |
| Server inside the APK | `https://nivaran.3.105.246.159.sslip.io`, the same one that the website uses |

**1. Install the app (no Expo account needed):**

<table>
  <tr>
    <td><img src="docs/images/android-qr.png" alt="QR code to install the Takrarsathi Android app" width="160" /></td>
    <td>
      Scan the code, or open <a href="https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds/e0b8c271-1605-4ac3-8da8-ca4f764cb381"><b>the install page</b></a> on the phone. The <a href="https://expo.dev/artifacts/eas/FvECEFNcjyOM4kwz9FUmgF6bqufcwOZoCp4CKJCDmwE.apk">APK file</a> itself is 70 MB.<br /><br />
      Version 2.0.0 with the new look, built on 31 December 2026 from <code>main</code>. Expo keeps a build for about two weeks; newer ones are on the <a href="https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds">builds page</a> (Expo login).<br /><br />
      <b>An older Takrarsathi or Nivaran app must be removed first</b>: it was signed with another key.<br /><br />
      If Android warns about an unknown app: <b>Settings</b>, allow this source, go back, <b>Install</b>.
    </td>
  </tr>
</table>

**2. Try changes on a phone without a build:**
- Install [Expo Go](https://expo.dev/go) on your Android phone (same Wi-Fi as your laptop).
- From the repo root run: `uv run 01_Source_Code/Other_Files/start.py --phone`
- Scan the QR code shown in the terminal. Use any fake phone number and code `123456`.

**3. Build a new APK:**
- Automatically runs whenever changes under `01_Source_Code/Frontend/citizen-app/**` are merged into `main`.
- Manually: GitHub → **Actions** → **Android APK Build (Expo EAS)** → **Run workflow** (uses the `EXPO_TOKEN` repository secret).
- Or locally (requires an Expo account with access to `atharvchaskar333s-team/nivaran-citizen`):

```bash
cd 01_Source_Code/Frontend/citizen-app
npm ci
npx expo-doctor
npx tsc --noEmit && npm test
eas login
eas build --platform android --profile preview
```

**4. Check the Android JS bundle locally without Expo cloud:**

```bash
cd 01_Source_Code/Frontend/citizen-app
npx expo export --platform android --output-dir .tmp-android-export
```

**No Android phone?** <https://www.takraarsathi.in> is the same app in any browser.

<details>
<summary><b>Use your own PostgreSQL</b></summary>

Use a separate Supabase project or a local PostgreSQL with pgvector, never the live database. Set `DATABASE_URL`, then:

```bash
cd 01_Source_Code/Backend
uv run python scripts/run_migrations.py
uv run python scripts/seed_supabase.py      # add --skip-embeddings without a Gemini key
```

</details>

## API

The full list, with every field, is at `http://localhost:8000/docs` when the backend runs on your computer. The live
server answers under `https://www.takraarsathi.in/api/` and does not publish those pages. Requests carry the
sign-in token as `Authorization: Bearer <token>`.

| Purpose | Main endpoints | Who |
|---|---|---|
| Sign in | `POST /api/auth/citizen/anonymous`, `…/otp/start`, `…/otp/verify`, `POST /api/auth/officer/login` | Everyone |
| Citizen chat | `POST /api/chat` (primary text/voice/photo/location chat + confirmations) | Citizen |
| Report (compatibility) | `POST /api/media/upload`, `POST /api/grievances/intake-draft`, `POST /api/grievances` | Citizen |
| Follow | `GET /api/grievances/my`, `GET /api/grievances/{id}`, `POST /api/grievances/{id}/dispute` (confirm or reopen; max 5 disputes), `POST /api/tts` | Citizen |
| WhatsApp, SMS and calls | `POST /api/extensions/channels/whatsapp`, `…/sms`, `…/textbee`, `…/call` | The gateway, Twilio and textbee (secret or signature) |
| Update calls | `GET /api/calls/sounds/{name}.mp3`, `POST /api/calls/{id}/answer`, `POST /api/calls/{id}/ended` | Twilio (signed) |
| Work on a case | `GET /api/admin/queue`, `PATCH /api/grievances/{id}/status`, `…/assign`, `…/category`, `…/field-worker`, `POST …/notify` | Officer |
| Work in the field | `GET /api/field/cases`, `POST /api/field/cases/{id}/start`, `…/done` | Field worker |
| Make logins | `GET` and `POST /api/admin/officers`, `PATCH …/{id}`, `POST …/{id}/password` | Head of the district |
| Watch the district | `GET /api/admin/events` (live), `…/sla-alerts`, `…/duplicates`, `…/hotspots`, `…/analytics`, `POST …/assistant` | Officer |
| Proof on a copy | `GET /api/admin/proof`, `…/seal`, `POST …/tamper`, `…/rules` | Supervisor |
| Drill, only on a computer for tests | `GET` and `POST /api/admin/drill` | Supervisor |
| Records | `GET /api/audit-logs`, `GET /api/admin/work-orders`, `GET /api/admin/notifications` | Officer |
| Schemes | `GET /api/schemes` for everyone, `POST /api/schemes/match`, `/api/schemes/ask` | Citizens |
| Reference | `GET /api/categories`, `/api/departments`, `/api/district`, `/api/health` | Everyone |
| Departments | `POST /api/webhooks/work-orders/{id}/complete` | Signed message |

## Settings

[`.env.example`](../01_Source_Code/Other_Files/.env.example) lists the settings you may need. Limits and timeouts, with their defaults, are in
[`01_Source_Code/Backend/app/config.py`](../01_Source_Code/Backend/app/config.py). Remove the lines you have no real value for: an example key left in
the file is treated as a real one. A live server needs these before it starts:

| Setting | Rule |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | PostgreSQL with pgvector |
| `JWT_SECRET` | At least 32 random characters |
| `CITIZEN_IDENTITY_PEPPER` | At least 32 random characters, different from `JWT_SECRET`. **Never change it later**: citizens would lose access to their complaints |
| `CITIZEN_OTP_PROVIDER` | `twilio` |
| `DEMO_OFFICER_PASSCODE` | First password of the login `collector`, at least 16 characters |

`uv run python scripts/check_keys.py`, in `01_Source_Code/Backend/`, shows which AI keys work without printing them.

## Tests and measurements

```bash
cd 01_Source_Code/Backend && uv run pytest -q                              # no network or keys needed
cd 01_Source_Code/Backend && uv run python evals/eval_suite.py --strict    # updates evals/baseline_report.json
cd 01_Source_Code/Frontend/admin-web && npm run build
cd 01_Source_Code/Frontend/citizen-app && npx tsc --noEmit
cd 01_Source_Code/Other_Files/whatsapp && npm ci --ignore-scripts && npm test
```

The same backend tests also run on a real, empty PostgreSQL on your own computer. Never point them at the live database:

```bash
cd 01_Source_Code/Backend && TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:5432/postgres TEST_POSTGRES_DISPOSABLE=1 uv run pytest -q
```

The apps are also tested the way people use them: in a real browser, and in the real Android app on an emulator. Each script
starts its own server with made-up data, needs no key and contacts nobody:

| Script | What it proves |
|---|---|
| [`01_Source_Code/Frontend/citizen-app/tests/journey.mjs`](../01_Source_Code/Frontend/citizen-app/tests/journey.mjs) | Citizens file, follow, dispute and close in three languages, also without internet |
| [`01_Source_Code/Frontend/citizen-app/tests/android-login.mjs`](../01_Source_Code/Frontend/citizen-app/tests/android-login.mjs) | Sign-in on small Android screens, with the keyboard open and with large letters |
| [`01_Source_Code/Frontend/citizen-app/tests/schemes.mjs`](../01_Source_Code/Frontend/citizen-app/tests/schemes.mjs) | Schemes, helper, profile and own data in three languages, on a phone and a wide screen |
| [`01_Source_Code/Frontend/admin-web/tests/journey.mjs`](../01_Source_Code/Frontend/admin-web/tests/journey.mjs) | Every role signs in and sees only its own work |
| [`01_Source_Code/Other_Files/tests/demo_video.mjs`](../01_Source_Code/Other_Files/tests/demo_video.mjs) | Records the demo: phone and dashboard side by side |

Results of 30 December 2026, unless another day is named:

| Check | Result |
|---|---|
| Backend tests (31 December, in the folders of this repository) | **2,180 passed, 12 skipped** (the skipped ones need PostgreSQL) |
| WhatsApp gateway tests | 4 of 4 |
| WhatsApp, then a call, and SMS: filed from start to end on a local server | Passed, with Twilio and textbee played by the test |
| Backend tests on a real PostgreSQL | 442 passed |
| A complaint filed on the website appears on an open dashboard (local server) | Passed, within a second |
| Citizen journeys in the browser | 12 of 12 |
| Officer journeys in the browser | 9 of 9 |
| Citizen app (`tsc --noEmit`, `npm test`, `expo-doctor`) | Passed |
| Demo of the seven extensions (`scripts/extension_demo.py`) | 7 of 7 |
| 30 new complaints with the real AI (15 typed, 10 photo, 5 spoken, 3 languages; 27 December) | 26 sorted as expected, 4 held for an officer |
| Sensitive cases missed or closed by the AI; personal details leaked (same 30) | 0 |
| Organisers' requirements ([REQUIREMENTS.md](docs/harness/REQUIREMENTS.md)) | 25 of 25 work |
| Delay risk on 496 past cases | ROC-AUC 0.63 on cases it has not seen (0.68 on its own history): a rough guide. The alerts at half and three quarters of the time are fixed rules |

> [!NOTE]
> These sets are small and made up, and the rules were improved with them. They show that the rules still hold, not how
> well the system would do with real citizens.

## Deploy and operate

> [!NOTE]
> This submission repository deploys nothing. The live system is built from the team's development repositories, where the same
> files stand in the main folder. The workflows are kept in [`Other_Files/.github/`](../01_Source_Code/Other_Files/.github) for reading.
> What follows describes the development repositories.

> [!IMPORTANT]
> Pushing to `main` there changes the live system. Read [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) first.

```mermaid
flowchart LR
    push(["Push to main"]) --> checks["Four checks<br/>secrets, tests,<br/>dashboard, app"]
    checks -->|all pass| build["Build, then<br/>check settings"]
    build --> copy["Copy the<br/>database"]
    copy --> migrate["Update the<br/>tables"]
    migrate --> restart["Restart and<br/>check health"]
    push --> vercel["Vercel publishes the website:<br/>citizens and officers"]
    push -->|app changed| eas["Expo builds the<br/>Android app"]
```

If a check or a setting is wrong, the old version keeps running. Changes to documents alone do not restart the server.

The website belongs to the Vercel project of the fork `Hackmaass/Takrarsathifork`. It publishes when Omkar pushes there, so after a
change in `01_Source_Code/Frontend/` the fork must be brought up to date. Server and Android app are built from this repository.

| Need | Where |
|---|---|
| Is it healthy, and which services are on? | <https://www.takraarsathi.in/api/health> |
| Slowest requests | `GET /api/admin/performance`, as an officer |
| Change a key or the first officer password | GitHub secrets: [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) |
| Go back to the previous version | [docs/harness/DEPLOY.md](docs/harness/DEPLOY.md) |
| What did the agents decide, and why? | [Langfuse](https://cloud.langfuse.com/project/cmx6itp0h01tcad0j9ua78vqt/traces): traces of the five steps, without the citizen's words |
| Switch real calls and messages on or off | GitHub variable `NOTIFICATION_MODE` (`live` or `mock`), then run **CI & Deploy** |
| Android builds | [Expo builds page](https://expo.dev/accounts/atharvchaskar333s-team/projects/nivaran-citizen/builds) |

## Project layout

```text
01_Source_Code/
  Frontend/                One website: citizens at /, officers at /officer/
    admin-web/             Officer dashboard
    citizen-app/           Citizen app for Android and web
  Backend/
    app/routers/           API endpoints
    app/agents/            The five-step pipeline
    app/services/          Rules, AI, speech, messages, decision log
    app/extensions/        The seven extensions, and channels/ (WhatsApp, SMS, calls, email)
    app/db.py              Every read and write, for PostgreSQL and memory
    tests/                 Backend tests
    evals/                 Safety and routing measurements
    scripts/               Migrations, sample data, key check, extension demo
  Database/                Full schema and numbered migrations
  Other_Files/
    start.py               Starts everything with one command
    data/                  Category Master, departments, past complaints, policy updates V2 to V4
    whatsapp/              The gateway between one WhatsApp number and the server
    extension-console/     Developer page for the seven extensions
    tests/                 Shared browser tools and the demo recorder
    docker-compose.yml     Containers
    .env.example           Every setting
    .github/, vercel.json  Deployment files of the live system, kept for reading
02_Documentation/          This file, project overview, architecture diagram, docs/ with all guides
03_Demo/                   Screenshots
04_Test_Cases/             Test cases and sample data
05_Presentation/           Slides
06_Setup_Instructions/     Installation, Python packages, environment variables
```

## Contributing

1. Work on a branch. Never push straight to `main`: in the development repositories that changes the live system.
2. Write a failing test before you change behaviour. Never weaken a test or a safety rule to make it pass.
3. Use made-up people in tests and examples. Never commit `.env`, and never test on the live database.
4. Run the commands in [Tests and measurements](#tests-and-measurements), then open a pull request. GitHub runs the same
   checks before anything can go live.

## Known limits

- Departments are made up, so work orders on the live server are recorded as simulated. No real department receives them.
- Real calls and messages are limited to the team's own numbers (`TEST_CONTACTS`).
- WhatsApp and "Call me" are built into the live server, but not switched on there yet. WhatsApp was tried with real messages on a test server.
  "Call me" and SMS through textbee were tested without a real phone so far.
- WhatsApp works only while the gateway runs on the team's computer, and WhatsApp can block a number that uses an unofficial program.
- Speech was tested with computer-made voices, not yet with real people. The Android app was tested on an emulator; voice, photo and
  location still need a check on real phones.
- The Android build linked above contains a repair for the keyboard, which used to cover the text box of the chat. It still has to be
  checked on a real phone.
- Personal details are removed from text only. A voice recording or photo reaches the AI services with everything that
  can be heard or seen in it, and the name of a third person in free text is not always redacted.
- A citizen can always say "not fixed", and the same case opens again. From the fifth time on, a person is asked to step in each time.
- The backend runs as one process on one server.

The full list, with the test behind each finished item, is in [docs/BACKEND_STATUS.md](docs/BACKEND_STATUS.md).

## Documents

| Read this | To |
|---|---|
| [HANDOFF.md](HANDOFF.md) | **Start here** to take over: status, access, keys, next tasks |
| [CHANNELS.md](docs/CHANNELS.md) | Set up complaints by WhatsApp, "Call me", SMS, phone and email |
| [DESIGN.md](DESIGN.md) | See the rules of the interface: colours, letters, the kilometre stone |
| [FOR_THE_UI.md](docs/extensions/FOR_THE_UI.md) | Find the seven extensions on the screen |
| [DEMO_SCRIPT.md](docs/harness/DEMO_SCRIPT.md) | Follow the 4-minute demo script (routine, sensitive, duplicate) |
| [REQUIREMENTS.md](docs/harness/REQUIREMENTS.md) | Check every organizer requirement with proof |
| [FINISH_HARNESS.md](docs/harness/FINISH_HARNESS.md) | See the final hardening fixes and verification checklist |
| [START_HERE.md](docs/START_HERE.md) | First steps, data, and team rules |
| [BACKEND_MAP.md](docs/BACKEND_MAP.md) | Follow one complaint through the code, file by file |
| [CONTRACT.md](docs/harness/CONTRACT.md) | Know the rules shared by the apps and the backend |
| [BACKEND_STATUS.md](docs/BACKEND_STATUS.md) | See what is done, partly done and missing |
| [architecture.md](docs/architecture.md) | Look up tables, storage and technology choices |
| [DEPLOY.md](docs/harness/DEPLOY.md) | Deploy, or go back to the previous version |
| [HACKFUSION_REQUIREMENTS.md](docs/HACKFUSION_REQUIREMENTS.md), [problem.md](docs/problem.md), [datasets.md](docs/datasets.md) | Check what the organisers ask for and what the data contains |

## License

[MIT](../LICENSE). Made for HackFusion 4.0 by Team Dranzer: Atharv Chaskar, Prathamesh Patil and Nikhil Awadhwal.

Live web app: [www.takraarsathi.in](https://www.takraarsathi.in) (officer dashboard at [`/officer/`](https://www.takraarsathi.in/officer/)).
