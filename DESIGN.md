# Design

Nivaran looks like the things a district already trusts: the blue enamel plate on a street corner and the stone beside the road.
Flat paint, one deep blue, square-cut white sheets, one typeface. It is formal, but not pale: the colours that mean something are
at full strength, and nothing else has a colour. The front page has the district itself as a relief model, and the model always
says something: where complaints are, where one of them is now, what is fixed. The tokens live in `citizen-app/src/theme.ts`;
change them there, not in a screen.

The officer dashboard uses the same tokens (`admin-web/src/index.css`).

## Not here

These make an interface look generated, and they were taken out on purpose. Do not bring them back.

- Gradients and washes behind a page, shadows under things that do not float, glass.
- Pills and very round corners. Everything has one corner of 6 px, a tag 4 px.
- Rows of equal number cards, ring charts and gauges. A number stands in a sentence or in a bar that shows its share.
- A picture in a coloured tile, and a different colour for each kind of work.
- Bars that float above the page. Every bar is attached to an edge.
- Small facts strung together with dots. They stand apart, or a comma joins them.

## The plate

`Plate` in the citizen app, `.plate` in the dashboard: flat `#143A82` with a thin white line inside its edge, words in white. It
is for a name that a person looks for: the open case, and the six common problems on the citizen's first screen. Not for panels.

## The logo

The first letter of निवारण is a kilometre stone. The vowel sign of नि already draws an arch over its letter; here the arch is
the stone, the headline is the edge of its cap, and the yellow in it is a small light.

- In Marathi and Hindi the logo is the whole word. In English it is the first letter with "Nivaran" beside it.
- Letters are white on blue or ink on white. The light stays yellow, except in the one-colour Android icon.
- `citizen-app/scripts/logo/logo.py` draws it and `logo.mjs` paints every size. Change it there, not in a picture.

## The kilometre stone

The sign of one complaint. Its number is the time left on the promise, and it looks the same in the chat, in the citizen's list,
in the officer's list and on the case page.

| Cap | Meaning |
|---|---|
| Blue | On time |
| Yellow | The day is near, or a question is open to the citizen |
| Red | The day has passed |
| Green | The citizen said yes |

On a plate the stone has a white rim, or a blue cap is lost on the blue. The cap shows the deadline only. Danger is a separate red "Critical" tag, always with a word and a sign, never colour alone.

## Colour

| Use | Value |
|---|---|
| Blue: the main button, the person's own words, steps that are done, focus | `#1650C8` (`paint`), pressed `#103C96` |
| Plate blue: the bar at the side and on top, the plate | `#143A82` (`room`) |
| Ink: text | `#0E1E40`, quiet text `#34435F` |
| Page, panels, thin lines | `#DFE8F6`, `#FFFFFF`, `#CDDBF0` |
| Gold: something waits for you, a near day | `#F0B429` |
| Late, done | `#B3201E`, `#1E7A46` |
| The four states: waiting, going on, late, fixed | `#F0B429` with ink text; `#1650C8`, `#B3201E`, `#1E7A46` with white text |

- Gold, red and green are states, never a button. A state has one colour everywhere: its part of the line on the
  overview, the head of its part in a list, its stone.
- The picture of a kind of work (water, light, roads) has no colour of its own: blue on white, white on a plate. The words always
  stand beside it. The table is `src/kinds.ts` in the citizen app and `src/lib/kinds.ts` in the dashboard; keep the two the same.
- The page is one flat colour. A sheet is white, without a line or a shadow. Only what opens above the page has a shadow. No sheet
  stands inside a sheet.
- Charts are straight bars. Red is late, blue is in time. How complaints stand uses `#1650C8`, `#0F9D7C` and `#D99A00`, checked for
  colour-blind readers. The name and the number stand beside every part.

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
- The front page opens and ends on deep blue; the steps between stand on a light page, and the ground changes softly.
- The front page has one scene (three.js): the map. Scrolling flies the camera: the whole district, a street light in Kinwat, the
  office in Nanded, the real road back, Kinwat again, the hotspots of one kind of problem, and the whole district fixed. The card
  with the days goes with the complaint. The page scrolls as always; only the picture follows. See `citizen-app/src/landing/`;
  the camera positions are in `world/tour.ts`.
- The land rises once when the page opens, then the rivers run, then the points come in. After that only the points that wait move.
- With "reduce motion" on, each scene is a still picture. Without WebGL a picture of the map stands there.

## The map

- Hills are sage green in the river plain and warm on the heights, with blue shadows. The light always comes from the top of the
  screen: from below, hills look like holes. They stand about 25 times too high, or the district would look flat.
- Points use the colours of the states: yellow waits, blue is being fixed, green is fixed. They are the 800 made-up complaints of
  `data/mock_grievance_history.csv`; each one stands somewhere near the town of its taluka, not at a real address.
- Orange heat is only for "where is this reported"; it is not a state.
- The map fades into the page where the words stand (`--clear` in `landing.css`), so words never lie on hills.
- "© OpenStreetMap contributors" in the footer is a condition of the licence. Keep it.

## Words

Short sentences that a person would say aloud. In Marathi and Hindi first, then English. Every picture has a word beside it.
Buttons say what happens. The front page says that this is a prototype with sample data; keep that line.

## How a page is built

- The title stands on the page itself, with the search and the one button that belongs to it beside it. Then the filters as
  words with a line under the chosen one. Then the list.
- A row in a list always has the same order: the stone, the picture of the work, its name, the place, then how it stands.
- Facts stand in ruled rows: the name of the fact on the left, the fact on the right (`Fact` in the citizen app).

## The officer dashboard

- All pages stand in one bar at the left: the daily ones first, then the others. On a phone three pages and "More" stand at the
  bottom, and "More" opens a sheet with all of them.
- The overview starts with one line: waiting, being worked on, fixed. Each part is as wide as its share and opens its list. Below it
  one sentence says how many are late or may run late.
- Then the deadlines as a road: each open complaint is a stone at its day.
- One filled blue button on a page: the next thing to do. On a case it stays at the bottom, with the reason beside it.
- After a decision the same place offers the next complaint, or says that nothing else waits.
- Lists start with what waits for the officer. Beside an open case the list stays on wide screens.
- Details of a case are folded until somebody asks.
- Logs and old cases are rows with three parts (`.record`): which case, what happened, who and how it ended. On a narrow panel
  the parts stand below each other. No table that has to be pushed sideways.
- Every day and time is written by `formatDay` and `formatTime`: 28 Dec, 3:57 pm.

## For everybody

- Everything works with the keyboard alone. The thing in focus has a visible ring and never lies behind a bar.
- For a finger every control is at least 44 px high. The stones on the line of deadlines and the small talukas on the map drawing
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
| Logo | Drawn in code for this project: `citizen-app/scripts/logo`. The letters वारण are Anek Devanagari |
| Small stones | Drawn in code for this project: `node citizen-app/scripts/landing/bake.mjs` |
| Borders, rivers, roads | OpenStreetMap contributors, Open Database Licence, by `citizen-app/scripts/landing/map.py` |
| Hills | NASA SRTM, from the open Terrain Tiles on AWS, by the same script |
| The district under the counts | The same open data, by `citizen-app/scripts/landing/rooms.py` |
| Still of the map | Taken from the front page: `public/landing/map.webp`, `admin-web/public/map.webp` |
