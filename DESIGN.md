# Design

Takrarsathi looks like the roadside of Nanded: a district road's kilometre stone, with a black cap on whitewashed concrete and
letters painted by hand. The yellow of a work helmet marks what the person can do. The tokens live in
`citizen-app/src/theme.ts`; change them there, not in a screen.

The officer dashboard uses the same paint (`admin-web/src/index.css`), without the pictures: there the work comes first.

## The logo

The first letter of तक्रारसाथी is a kilometre stone. The vowel sign of नि already draws an arch over its letter; here the arch is
the stone, the headline is the edge of its cap, and the yellow in it is the lamp that comes on.

- In Marathi and Hindi the logo is the whole word. In English it is the first letter with "Takrarsathi" beside it.
- Letters are whitewash on black or black on whitewash. The lamp stays yellow, except in the one-colour Android icon.
- `citizen-app/scripts/logo/logo.py` draws it and `logo.mjs` paints every size. Change it there, not in a picture.

## The kilometre stone

The one sign to remember. Its number is the time left on the promise, and it looks the same on the front page, in the chat,
in the citizen's list, in the officer's list and on the case page.

| Cap | Meaning |
|---|---|
| Black | On time |
| Yellow | The day is near, or a question is open to the citizen |
| Red | The day has passed |
| Green | The citizen said yes |

The cap shows the deadline only. Danger is a separate red "Critical" tag, always with a word and a sign, never colour alone.

## Colour

| Use | Value |
|---|---|
| Black paint: header, text, the person's own words | `#14110D`, quiet text `#544D40` |
| Whitewash: page, surface | `#E9E5D8`, `#FCFAF3` |
| Helmet yellow: the button to press, a question, a near day | `#FFB400` |
| Late, done | `#B3201E`, `#1E7A46` |

There is no blue and no gradient. Edges are straight, corners 4 px, as on a painted wall.

Text has a contrast of at least 4.5 to 1. Text on yellow is ink, never white.

## Type

Yatra One for headings and for the numbers on the stones: it comes from the hand-painted signs of Mumbai's stations. It has one
weight, so it is never made bold (`headingWeight`). Our copy is repaired by `citizen-app/scripts/landing/yatra.py`: the original
loses all joined letters in text marked as Marathi, and hides the dot of नांदेड.

Anek Devanagari (its Latin letters included) for Marathi, Hindi and English, so all three languages carry the same weight.
Both files correct the font's own height with `ascent-override` and `descent-override`; without that the words sit too high in
buttons. The Android app uses the phone's own letters.

## Movement

- One curve, `cubic-bezier(0.23, 1, 0.32, 1)`. Work screens stay under 300 ms, a stone that grows into a case takes 360 ms.
- Movement shows where something came from: the stone in the row becomes the stone of the case, a new complaint slides into
  the officer's list, the four steps fill, the bars show the person's own voice.
- Keys move nothing on the screen. An officer who presses J forty times waits for nothing.
- The front page has one big scene (three.js): one stone under one dead street light, for five days. Scrolling moves the sun,
  the number is repainted at night, and the light comes on. The mouse is a torch. The page scrolls as always; only the picture
  follows. See `citizen-app/src/landing/`; the hours and camera positions are in `world/time.ts`.
- With "reduce motion" on, each scene is a still picture. Without WebGL the night photo stays.

## Words

Short sentences that a person would say aloud. In Marathi and Hindi first, then English. Every picture has a word beside it.
Buttons say what happens. The front page says that this is a prototype with sample data; keep that line.

## The officer dashboard

- One yellow button on a page: the next thing to do. On a case it stays at the bottom, with the reason beside it.
- After a decision the same place offers the next complaint, or says that nothing else waits.
- Lists start with what waits for the officer. Beside an open case the list stays on wide screens.
- Pages that are not needed every day are under "More pages". Details of a case are folded until somebody asks.
- Logs and old cases are rows with three parts (`.record`): which case, what happened, who and how it ended. On a narrow panel
  the parts stand below each other. No table that has to be pushed sideways.
- Every day and time is written by `formatDay` and `formatTime`: 28 Dec, 3:57 pm.

## For everybody

- Everything works with the keyboard alone. The thing in focus has a visible ring and never lies behind a bar.
- For a finger every control is at least 44 px high. The stones on the deadline road and the small talukas on the map drawing
  are narrower, because their neighbours stand close; the lists below them open the same complaints.
- A field has a name that a screen reader says, not only grey words inside it. The words on a button are part of its name.
- Words never stand on something that crosses them. On a tall screen the camera steps back (`back` in `world/time.ts`) so that
  the street lamp stays below the text.
- The page loads first, the 3D scene after it: only `useWorld.web.ts` may import `world/world.ts`, and only with `import()`.

## Where the pictures come from

| Picture | Source |
|---|---|
| Letters | Anek Devanagari, Ek Type, SIL Open Font Licence (`public/fonts/AnekDevanagari-OFL.txt`) |
| Icons | Lucide, ISC licence, drawn once as pictures |
| Painted letters | Yatra One, Catherine Leigh Schmidt, SIL Open Font Licence (`public/fonts/YatraOne-OFL.txt`), repaired |
| Logo | Drawn in code for this project: `citizen-app/scripts/logo`. The letters वारण are Anek Devanagari |
| Stone, soil, trees, wall, small stones | Painted in code for this project: `node citizen-app/scripts/landing/bake.mjs` |
