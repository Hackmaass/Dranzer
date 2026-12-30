# Design

Takrarsathi looks like the things a district already trusts: the stone beside the road and the hills of Nanded.
Flat paint, one bottle green, white pages, one typeface. There is no blue, except the water on the map. It is formal, but not pale: the colours that mean something are
at full strength, and nothing else has a colour. The front page has the district itself as a relief model, and the model always
says something: where complaints are, where one of them is now, what is fixed. The tokens live in `frontend/citizen-app/src/theme.ts`;
change them there, not in a screen.

The officer dashboard uses the same tokens (`frontend/admin-web/src/index.css`).

## Not here

These make an interface look generated, and they were taken out on purpose. Do not bring them back.

- Gradients and washes behind a page, shadows under things that do not float, glass.
- Pills and very round corners. Everything has one corner of 6 px, a tag 4 px.
- Rows of equal number cards, ring charts and gauges. A number stands in a sentence or in a bar that shows its share.
- A picture in a coloured tile, and a different colour for each kind of work.
- Bars that float above the page. Every bar is attached to an edge.
- Small facts strung together with dots. They stand apart, or a comma joins them.

## The green frame

Green is where somebody acts, white is what has to be read, pale green (`#DCEBE1`, `ground`) is what is chosen from.

- Dashboard: the bar at the top and the column at the right (`.act`) with the decision are flat `#0B4A36`. On that green the one
  thing to press is gold. The head of a page (`.room`) is plain ink on white.
- Citizen app: the bar with the two tabs, and `Band` with the hills of Mahur below it. "Speak" is the gold button.

## The logo

The mark is the letter त under the yellow cap of a kilometre stone. The name beside it reads तक्रारसाथी in Marathi and Hindi and Takrarsathi in English.

- Letters are white on green or ink on white. The cap stays yellow, except in the one-colour Android icon.
- `frontend/citizen-app/scripts/logo/logo.py` draws it and `logo.mjs` paints every size. Change it there, not in a picture.

## The kilometre stone

The sign of one complaint. Its number is the time left on the promise, and it looks the same in the chat, in the citizen's list,
in the officer's list and on the case page.

| Cap | Meaning |
|---|---|
| Black | On time, as on the stones of district roads |
| Yellow | The day is near, or a question is open to the citizen |
| Red | The day has passed |
| Green | The citizen said yes |

On green the stone has a white rim, or a black cap is lost. The cap shows the deadline only. Danger is a separate red "Critical" tag, always with a word and a sign, never colour alone.

## Colour

| Use | Value |
|---|---|
| Green: the main button, the person's own words, steps that are done, focus | `#0F6247` (`paint`), pressed `#0B4A36` |
| Frame: the bar on top, the column with the decision, the head of a screen in the citizen app | `#0B4A36` (`room`), quiet words on it `#D5E8DD` |
| Ink: text | `#111F19`, quiet text `#3A4840` |
| Page, thin lines, a quiet fill | `#FFFFFF`, `#D9E1DA`, `#E3EFE7` |
| Gold: something waits for you, a near day | `#F0B429` |
| Late, done | `#B3201E`, `#2A8038` |
| The four states: waiting, going on, late, fixed | `#F0B429` with ink text; `#22302A`, `#B3201E`, `#2A8038` with white text. On the frame "going on" is white with ink text |

- Red and the leaf green of "fixed" are states, never a button. A button on white is the darker bottle green. Gold means "your turn": a state on
  white, and on the green frame the one button to press. A state has one colour everywhere: its part of the line on the
  overview, the head of its part in a list, its stone.
- The picture of a kind of work (water, light, roads) has no colour of its own: green on white, white on the frame. The words always
  stand beside it. The table is `src/kinds.ts` in the citizen app and `src/lib/kinds.ts` in the dashboard; keep the two the same.
- The page is white. A list lies on it without a box; a form or a group of rows may have one thin line round it. Only what opens
  above the page has a shadow. No box stands inside a box.
- Charts are straight bars. Red is late, green is in time. How complaints stand uses `#0F6247`, `#7FB79B` and `#D99A00`, which also
  differ in lightness. The name and the number stand beside every part.

Text has a contrast of at least 4.5 to 1. Text on gold is ink, never white.

## Type

Anek Devanagari (its Latin letters included) for Marathi, Hindi and English, so all three languages carry the same weight.
Headings and the numbers on the stones are its bold. English headings are set a little tighter; Marathi and Hindi never are.
The font rules correct the font's own height with `ascent-override` and `descent-override`; without that the words sit too high in
buttons. The Android app uses the phone's own letters.

## Movement

- One curve, `cubic-bezier(0.23, 1, 0.32, 1)`. Work screens stay under 300 ms, a stone that grows into a case takes 360 ms.
- Movement shows where something came from: the stone in the row becomes the stone of the case, a new complaint slides into
  the officer's list, the four steps fill, the bars show the person's own voice.
- Keys move nothing on the screen. An officer who presses J forty times waits for nothing.
- The front page opens and ends on bottle green; the steps between stand on a light page, and the ground changes softly.
- The front page has one scene (three.js): the map. Scrolling flies the camera: the whole district, a street light in Kinwat, the
  office in Nanded, the real road back, Kinwat again, the hotspots of one kind of problem, and the whole district fixed. The card
  with the days goes with the complaint. The page scrolls as always; only the picture follows. See `frontend/citizen-app/src/landing/`;
  the camera positions are in `world/tour.ts`.
- The land rises once when the page opens, then the rivers run, then the points come in. After that only the points that wait move.
- With "reduce motion" on, each scene is a still picture. Without WebGL a picture of the map stands there.

## The front page: Vishnupuri in 3D

`frontend/citizen-app/src/vishnupuri/`, modelled on coloniazacamil.com: a greeting, how to move, then a village that comes out of the ink.
It replaced the relief map of the district in the browser. That page still stands in `src/landing/`; the import in `StartScreen.tsx` chooses.

- Only here: dark pills that float over the picture, and tall letters (League Gothic for Latin, Teko for Devanagari). The work screens keep the rules above.
- Pins have the colours of the states. A white diamond is a real place, not a complaint.
- Everything that stands in the village comes from `scripts/landing/vishnupuri.py`: buildings, heights, years, trees, roads, water and power
  lines. Colours, traffic, people and street lights are drawn, and the page says so. Do not add a building by hand.
- Google Maps pictures may not be copied into the page. The names of the sources under "How it works" are conditions of their licences.
- `world.ts` draws, `view.ts` holds the camera (tested by `tests/village.mjs`), `useVillage.web.ts` is the loop and the hand of the visitor.

## The map of the district (the earlier front page)

- Hills are sage green in the river plain and warm on the heights, with green-grey shadows. The light always comes from the top of the
  screen: from below, hills look like holes. They stand about 25 times too high, or the district would look flat.
- Points use the colours of the states: yellow waits, black is being fixed, green is fixed. They are the 800 made-up complaints of
  `data/mock_grievance_history.csv`; each one stands somewhere near the town of its taluka, not at a real address.
- Orange heat is only for "where is this reported"; it is not a state.
- The map fades into the page where the words stand (`--clear` in `landing.css`), so words never lie on hills.
- "© OpenStreetMap contributors" in the footer is a condition of the licence. Keep it.

## Words

Short sentences that a person would say aloud. In Marathi and Hindi first, then English. Every picture has a word beside it.
Buttons say what happens. The front page says that this is a prototype with sample data; keep that line.

## How a page is built

- The title stands at the top, with the search and the one button that belongs to it beside it. Then the filters as
  words with a line under the chosen one. Then, on white, the list.
- A row in a list always has the same order: the stone, the picture of the work, its name, the place, then how it stands.
- The state of a part of a list is said once, in a small tag above it that stays in sight, not on every row.
- Facts stand in ruled rows: the name of the fact on the left, the fact on the right (`Fact` in the citizen app).

## The officer dashboard

- Five places in the bar at the top: Today, Complaints, District, Office, Assistant. The pages of a place are tabs below the bar. On a phone
  four places stand at the bottom and the assistant in the bar.
- **Today** fits on one screen: how many wait, where they are, and the next complaint with its button (`NextUp`). A complaint that is
  pointed at lights its taluka; a taluka that is chosen filters the complaints. The deadlines as a road come below. The other roles have the same
  three parts, with their piles in the middle.
- **Complaints** is one screen with three parts: the list, the case, the decision. Each scrolls by itself. The first complaint opens by
  itself, but never a private one. Below 1280 px the list and the case are two pages, and the decision stays at the bottom.
- A case has four tabs: Complaint, Work, Citizen, Why and history. Nothing in them is folded. A gold dot marks a tab that needs somebody, and the
  decision names it as well.
- After a decision the gold button is the next complaint, or the column says that nothing else waits.
- What is compared stands side by side (similar reports). What is chosen from stands beside what it opens (teams, map, delays).
- Logs and old cases are rows with three parts (`.record`): which case, what happened, who and how it ended. On a narrow panel
  the parts stand below each other. No table that has to be pushed sideways.
- Every day and time is written by `formatDay` and `formatTime`: 28 Dec, 3:57 pm.

## The citizen app

- Two tabs: the chat and "My complaints", with the number of answers that are missing. From 1000 px both stand side by side.
- The first screen has one large thing to press, "Speak". "Talk with me" and the photo stand below it, then six common problems. In a
  conversation the same three stand in one row with the text field, and make room as soon as somebody types.
- "My complaints" starts with those that need the person's answer.
- A complaint is a way from top to bottom (`Steps`). What there is to know or to answer stands at the step where it is now.

## For everybody

- Everything works with the keyboard alone. The thing in focus has a visible ring and never lies behind a bar.
- For a finger every control is at least 44 px high. The stones on the line of deadlines
  are narrower, because their neighbours stand close; the lists below them open the same complaints.
- A field has a name that a screen reader says, not only grey words inside it. The words on a button are part of its name.
- Words never stand on something that crosses them. On a tall screen the camera steps back (`back` in `world/tour.ts`) so that
  the map stays below the text.
- The page loads first, the 3D scene after it: only `useWorld.web.ts` may import `world/world.ts`, and only with `import()`.

## Where the pictures come from

| Picture | Source |
|---|---|
| Letters | Anek Devanagari, Ek Type, SIL Open Font Licence (`public/fonts/AnekDevanagari-OFL.txt`) |
| Icons | Lucide, ISC licence, drawn once as pictures |
| Logo | Drawn in code for this project: `frontend/citizen-app/scripts/logo` |
| Small stones | Drawn in code for this project: `node frontend/citizen-app/scripts/landing/bake.mjs` |
| Borders, rivers, roads | OpenStreetMap contributors, Open Database Licence, by `frontend/citizen-app/scripts/landing/map.py` |
| Hills | NASA SRTM, from the open Terrain Tiles on AWS, by the same script |
| The district under the counts | The same open data, by `frontend/citizen-app/scripts/landing/rooms.py` |
| Still of the map | Taken from the front page: `public/landing/map.webp`, `frontend/admin-web/public/map.webp` |
