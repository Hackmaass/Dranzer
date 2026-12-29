# Design

Nivaran looks like a careful public service: white pages, one typeface, thin lines, and one blue for everything that can be
pressed. It has one picture, a relief model of the real Nanded district, and the picture always says something: where complaints
are, where one of them is now, what is fixed. Nothing else decorates a page. The tokens live in `citizen-app/src/theme.ts`;
change them there, not in a screen.

The officer dashboard uses the same tokens (`admin-web/src/index.css`).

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

The cap shows the deadline only. Danger is a separate red "Critical" tag, always with a word and a sign, never colour alone.

## Colour

| Use | Value |
|---|---|
| Blue: buttons, links, header of the app, the person's own words | `#17427F` (`paint`), pressed `#10325F` |
| Ink: text | `#14284A`, quiet text `#47546A` |
| Page, surface, thin lines | `#F3F5F8`, `#FFFFFF`, `#D3DAE4` |
| Yellow: something waits for you, a near day | `#FFB400` |
| Late, done | `#B3201E`, `#1E7A46` |

Blue is the cap of a city or district road's stone in India. Yellow, red and green are states, never decoration and never a
button. There is no gradient. Corners are 4 px.

Text has a contrast of at least 4.5 to 1. Text on yellow is ink, never white.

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

## The officer dashboard

- One filled blue button on a page: the next thing to do. On a case it stays at the bottom, with the reason beside it.
- After a decision the same place offers the next complaint, or says that nothing else waits.
- Lists start with what waits for the officer. Beside an open case the list stays on wide screens.
- Pages that are not needed every day are under "More pages". Details of a case are folded until somebody asks.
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
| Still of the map | Taken from the front page: `public/landing/map.webp`, `admin-web/public/map.webp` |
