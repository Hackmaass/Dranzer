# Product

<!-- impeccable:product-schema 1 -->

> Taken from the repository (HACKFUSION_REQUIREMENTS, DEMO_SCRIPT, STEP_3_APP, STEP_5_OFFICERS). The owner asked for a
> complete UI/UX revamp and left the direction to the designer, so points marked (assumed) were not confirmed.

## Platform

web

## Users

- **Citizens of Nanded district**, on a phone, often a cheap Android at 360 x 800, outdoors, in Marathi first, then Hindi
  or English. Many prefer to speak. Some share the phone with their family. The job: say what is wrong, and learn what happened.
- **Officers**, on an office computer in daylight, in simple English: district head (Collector), grievance officer,
  Tahsildar, department officer. The job: see what needs a person now, decide, and give the work out.
- **Field workers**, on a phone outdoors, in Marathi. The job: see today's work, start it, report it done.
- **Judges** (assumed secondary), who watch a 4 minute demo on a projector.

## Product Purpose

People do not know which office owns a problem, and complaints go late before anyone sees. In Takrarsathi a citizen only talks.
The official rulebook, not the AI, decides the department and the deadline. Success: the citizen says "it is fixed".

## Positioning

Only the citizen closes a case. Say it is not fixed, and the same case opens again.

## Capabilities and Constraints

- Text, voice and photo intake, and a spoken conversation. At most three questions, then a card, then a clear yes.
- Danger shows 112 at once. Sensitive complaints always wait for a person, hide the name, and never show the exact place.
- AI text always carries "AI suggestion, not verified". "Opened in Gmail" is never called "sent".
- Similar reports are linked, never merged or deleted. Every AI step is logged.
- The server decides what each role sees and does. The interface only follows it.
- Fixed citizen sentences come from the server in three languages. Do not reword them in the interface.
- The deployment, the API and the word rules must not change with the interface.

## Brand Commitments

Name: Takrarsathi (तक्रारसाथी). Mark: the letter त under the yellow cap of a kilometre stone. Voice: short, plain words that a person says aloud.

## Evidence on Hand

800 past cases and 30 official categories, all made up by the organisers. No real users, quotes or results exist yet.

## Product Principles

1. The next step is always the largest thing on the screen.
2. Show the promise: who owns it, by which day, and what is late.
3. A person can always see why, and which part a machine wrote.
4. Red is for danger only.
5. Never lose what somebody said.

## Accessibility & Inclusion

Controls at least 48 px high on phones. Devanagari needs generous line height. Text contrast at least 4.5:1. Never colour
alone. Works with a screen reader, reduced motion, large text, no internet and no voice.
