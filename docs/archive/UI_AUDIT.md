# UI audit: officer dashboard

Measured on the running app, 26 Dec 2026, at about 1282 x 666 CSS px, with 8 seeded tickets. Screens: dashboard, queue, case. The citizen app was read in code, not reviewed on screen.

## Hierarchy

**What the eye sees now:** 1. four solid coloured pills, 2. "Run 3 Demo Scenarios", 3. "Officer Dashboard", written twice.
**What it should see:** 1. the most dangerous open case, 2. how long is left, 3. the one action to take.

| Impact | Problem | Exact fix |
|---|---|---|
| 1 | With a live wire and a stalking report open, the top three were ration, litter and a school roof | Server order fixed. Add a 4 px red left bar and the time left on critical rows |
| 2 | Title twice; the first complaint starts 400 px down a 666 px screen | Delete the blue banner. First row starts at 160 px or less |
| 3 | Four pills in four solid colours compete, and "0 disputed" is the loudest red on the page | One text row: 14/20, weight 500, muted. Colour only when the count is above 0 and urgent |
| 4 | A demo button is the strongest action in a government tool | Move to a "Demo" item in the account menu |
| 5 | Every row says "Needs Human Review" in a two-line pill | Show priority and time left. One line, 24 px high, `white-space: nowrap` |
| 6 | 11 menu items at equal weight, the last ones cut off | Work (Dashboard, Complaints, Duplicates, Delays) / Tools / Records; 40 px rows, 240 px wide |
| 7 | Queue filters take 210 px before the first case | One 48 px bar: search, priority, department, "More filters" |
| 8 | The case page is about 3,700 px tall and states the department three times | Two columns: story on the left; sticky action panel on the right, 360 px |

## Typography

Now: 170 uses of `text-xs` and 34 of 11 px, against 140 semibold and 126 bold. When nearly everything is bold, nothing is. H1 is 28.8/32, H2 is 24/29, a ratio of 1.2, so levels blur. Body text runs past 100 characters a line.

| Role | Size/line | Weight |
|---|---|---|
| Page title | 28/36 | 650 |
| Section | 20/28 | 600 |
| Row title | 16/24 | 600 |
| Body | 16/26, max 65 characters | 400 |
| Meta | 14/20, muted | 400 |
| Label | 13/16, never smaller, no all-caps | 500 |

Use Outfit for the page title and logo only; Plus Jakarta Sans for the rest. **Both bundled fonts are Latin only**, so Marathi and Hindi fall back to whatever the device has. Bundle Noto Sans Devanagari, with line height at least 1.6.

## Spacing (8-point)

Page padding 32. Between sections 32. Card padding 24. Row padding 16 x 24. Icon to text 12. Chip padding 4 x 8. Buttons 40 high, 44 on touch. Corner radius: 8 for controls, 12 for cards (there are five radii today). One border **or** one shadow, never both.

## Colour

Blue is used 358 times, so it cannot mean "act here". Green marks *sensitive* cases, though green means safe.

Proposed identity: forest green, calm paper background, saffron only for attention. Contrast ratios are calculated.

| Role | Value | Contrast |
|---|---|---|
| Primary, main action only | `#0B5D3B` | 7.95 on white |
| Tint, selected row | `#E7F1EB` | 6.88 with primary text |
| Canvas | `#F6F8F6` | - |
| Text | `#14211B` | 15.58 on canvas |
| Muted text | `#52625A` | 6.05 on canvas |
| Control border | `#7C8C83` | 3.54 on white |
| Attention | `#8A4B08` on `#FFF6E8` | 6.34 |
| Danger, critical only | `#A61B1B` on `#FDF1F0` | 6.81 |

Do not use the State Emblem of India or imply official endorsement; its use is restricted by law.

## Why it looks cheap

1. **Everything shouts** (colour, weight): four solid pills, a bold on every line, and blue everywhere.
2. **Everything is a rounded box inside a rounded box** (layout): lists look like stacked cards.
3. **It talks about itself, not the work** (content): repeated titles, a demo button, `MOCK-WEBHOOK-D015` beside an officer's task.

**The one fix that changes most:** make the dashboard one severity-ordered list, with everything else quieter.

**Three changes that make it look far more expensive:** remove about 70% of the colour; replace card stacks with one table-like list and thin dividers; use four text sizes and two weights.

**Keep:** plain-language labels such as "Due in 7 days" and "Exact street pin hidden".
