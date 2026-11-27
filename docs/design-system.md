# SpamSentinel design system

The look of the A3 web app. Every value named here is a custom property in
`frontend/src/styles/tokens.css` (colours have a dark-mode value). Components and charts read the
tokens (charts through `useChartTheme` in `frontend/src/components/charts/plotly.ts`). To change the
look, edit the tokens and this note together.

## What is a token, and the exceptions

Tokens: every colour, font, font size, weight, line height, letter spacing, spacing step, radius,
rule (line) weight, control and row size, component width, shadow, motion duration and distance,
z-index, and every chart font size, line width, marker size, margin and hatch step.

Kept literal on purpose, and only these:

- Media-query breakpoints (30, 48 and 64 rem), because CSS custom properties cannot be used inside
  `@media`.
- The visually hidden pattern (`width: 1px; height: 1px; clip-path: inset(50%)`), a fixed
  accessibility idiom rather than a design value.
- The reduced-motion override (`0.01ms`), which switches motion off rather than styling it.
- Layout keywords and ratios: `100%`, `50%` centring, `fr` grid ratios, and the brand mark's own
  proportions in percent (the same drawing as `public/favicon.svg`, which has fixed hex colours
  because a favicon cannot read CSS variables).
- Per-chart geometry in data units: each chart's height, the score bar's bar thickness, the needle's
  overshoot (0.04 of the plot height) and each chart's hatch run (how far a hatch line moves along
  the score axis). These depend on the chart's own content.

## Subject, audience, job

- Subject: triaging accounts that may be spam, one queue at a time.
- Audience: community moderators, often volunteers with little time and no machine-learning
  background, often working in the evening after their day job.
- Job: get through the queue and make a defensible decision on each account. The score is an aid,
  not a verdict, and the app has to show where the model is unsure.

So the app is a moderator's work desk, not an analytics dashboard: the queue comes first, the page is
dense but calm, and the one bold thing on it is the review band.

## Palette

Five base colours, plus the status colours that always come with words.

| Name | Light | Dark | Role |
| --- | --- | --- | --- |
| Ledger paper | `#ECEFEA` | `#161D21` | Page background: a cool grey-green, like ledger paper or a desk blotter |
| Sheet | `#FBFCFA` | `#1D262B` | Work surfaces: the queue, the check form, the result, dialogs |
| Blue-black ink | `#1C2530` | `#E3E9E5` | Text, the score needle, toasts |
| Ledger green | `#1D5C4D` | `#72C4AA` | Actions, links, focus, success |
| Highlighter | `#F8DE85` fill, `#D3A321` hatch, `#8C6200` edge | `#4F4214` fill, `#9A7C26` hatch, `#E2B33F` edge | The review band, and nothing else |

Status and chart colours (words always come with them):

| Meaning | Text on tint (light) | Chart mark (light) | Text on tint (dark) | Chart mark (dark) |
| --- | --- | --- | --- | --- |
| Likely spam / error | `#A23A25` on `#F8E3DD` | `#C0462C` brick | `#FF9C86` on `#3D211B` | `#E8765C` |
| Likely genuine | `#2B5788` on `#E0EAF5` | `#3A6EA5` slate blue | `#9DC4F0` on `#1B2A3B` | `#6EA2DC` |
| Needs review | `#6E4A00` on `#FBEFC6` | `#8C6200` ochre | `#F0C75E` on `#382E12` | `#E2B33F` |
| Not reviewed (donut) | | `#76827A` | | `#74858C` |

Spam and genuine sit on a brick and blue pair, which stays apart for the common colour-vision
deficiencies. Needs review is told apart by the hatching and by its words, not by hue alone.

## Type

- Display: Bahnschrift (Windows 10 and later; a DIN design, the type of forms, signs and record
  cards). Bahnschrift ships with Windows only, so on macOS the stack falls back to DIN Alternate or
  Avenir Next, and elsewhere to Segoe UI and the system sans (`--font-display` in `tokens.css`). Used for headings, the
  sidebar, buttons, table headings and score figures. No web font is downloaded: the app runs
  offline for the marker, and a system face costs nothing to load.
- Text: the system UI face (Segoe UI, SF Pro, Roboto) for paragraphs, forms and table cells.
- Numbers use tabular figures everywhere a score or count lines up.

Scale (ratio about 1.2, base 16 px): 13, 14, 16, 19, 23, 28 px
(`--text-xs` to `--text-2xl`). Body line height 1.5; headings 1.2. Help text keeps a measure of
about 68 characters. Sentence case throughout; no all-caps labels, no eyebrow labels above
headings.

## Spacing, radius, elevation

- Spacing on a 4 px grid: 4, 8, 12, 16, 24, 32, 48 px (`--space-1` to `--space-7`).
- Radius follows hierarchy, not one value for everything: 2 px for the band track and tags,
  4 px for controls, 6 px for sheets, none for table rows.
- Elevation only for things that float over the page (side sheet, dialog, toast):
  one crisp ink shadow, `--shadow-overlay`. Sheets on the page have a rule, not a shadow.

## Layout

The A1 layout stays: a left sidebar (Dashboard, Check account, Batch triage, Insights, Help) and
the page to its right, left aligned, at most 72 rem wide. On phones the sidebar becomes a top bar.

```
+-------------+--------------------------------------------------+
| SpamSentinel| Batch triage                                     |
|             | Upload a CSV, then work down the queue.          |
| Dashboard   | +----------------------------------------------+ |
| Check       | | Queue   [batch v]                 [Delete]   | |
| Batch  <    | | 412 likely spam  88 needs review  ...        | |
| Insights    | | [histogram, band hatched]                    | |
| Help        | | Row Account  Score         Label     Reason  | |
|             | | 12  demo-12  0.91 [==|//|=] Likely spam ...  | |
| demo        | +----------------------------------------------+ |
| [Sign out]  | Add a batch (upload)                             |
+-------------+--------------------------------------------------+
```

- Queue first. Batch triage puts the queue at the top and the upload below it. The Dashboard
  opens with the highest-risk accounts still to review, then progress, then the charts.
- Sheets for work, paper for reading. The queue, the check form, the result and the Insights
  tools sit on sheets. Help and lead text sit on the paper with a rule between sections.
- Dense but calm: 14 px table text, rows about 40 px high, one rule under each row, no zebra
  stripes, no row shadows. Numbers right-aligned.

## The review band (the one bold element)

The review band is the stretch of scores where the model is least sure, 0.35 to 0.65 by default
and moved by a moderator's saved cutoff. It is drawn the same way wherever a score appears:

- an opaque highlighter fill (`--band-fill`),
- diagonal hatching over it, running bottom-left to top-right (`--band-hatch`, the
  `--band-pattern` token),
- a solid 2 px rule at each edge (`--band-edge`),
- an ink needle for the account's score where there is one,
- and words: "Review band 0.35 to 0.65", "Needs review".

Where it appears:

| Place | Implementation |
| --- | --- |
| Review band track (Check result, review side sheet, Insights) | `ReviewBand` in `components/ReviewBand.tsx`, styles in `ReviewBand.module.css` |
| Queue and Dashboard score cells | `ScoreCell` (same module): the score figure and a small track |
| Needs review label tag | `LabelTag` (same module): the swatch is the hatched band |
| Spam score chart and score histograms | `bandShapes` and `bandAnnotation` in `components/charts/band.ts`, using the same tokens and the hatch geometry from `lib/band.ts` |

The hatching keeps the band readable in greyscale and print. In Windows high-contrast mode the band
keeps its edge rules and the needle uses the system text colour.

## States and feedback

- Every page has a loading line, an empty state that says what to do next, and an error that says
  what happened and how to recover.
- Saves (decision, cutoff, model switch) confirm with a toast. Toasts are announced through live
  regions that exist from the first render, and each has a Dismiss button. Errors stay until
  dismissed.
- Focus: a 3 px ledger-green outline, 2 px off the element, on every control. A "Skip to the page"
  link is the first stop for keyboard users.
- Tables wider than a phone scroll inside their own labelled, focusable region (positioned, so
  visually hidden header text cannot widen the page); the page itself never scrolls sideways at 360 px.
- Motion only answers an action: the side sheet slides in (180 ms), toasts fade in. Both are off
  under `prefers-reduced-motion`.

## Review against the brief

The first draft of this plan, and what changed after checking it against the brief and the anti-goals:

| First draft | Why it read as a default | Revised to |
| --- | --- | --- |
| Bright blue accent (`#2C4FD1`) on grey | The stock admin-kit accent | Ledger green actions on grey-green paper, so the only loud colour left is the band |
| Every section in the same rounded, bordered card | The SaaS card kit the brief rules out | Sheets only for work surfaces; Help and lead text on paper; radius by hierarchy |
| Translucent yellow band shading | Easy to miss, gone in greyscale, a different look in each chart | Opaque highlighter fill with hatching and edge rules, one implementation for CSS and Plotly |
| Rounded pill badges in three colours | Colour-first, and pills on everything is a kit tell | Square-cornered tags with a swatch and the words; the Needs review swatch is the hatched band |
| A downloaded geometric sans | Generic, and a network call the offline marker cannot make | Bahnschrift (DIN) from the system for headings and figures, the system UI face for text |
| A dark navy sidebar | The admin-template tell | Sidebar on the paper with a rule, the brand mark drawn as a small band |
| Upload panel above the queue | Puts setup before the work | Queue first; upload below it |

## Contrast checks

WCAG 2.2 ratios, computed from the token hex values (script: relative luminance, `(L1 + 0.05) / (L2 + 0.05)`).
Text needs 4.5:1; focus rings, control borders and chart marks need 3:1.

| Pair | Light | Dark |
| --- | --- | --- |
| Ink text on paper | 13.34 | 13.84 |
| Ink text on sheet | 15.04 | 12.50 |
| Ink text on inset (`--color-surface-2`) | 12.23 | 10.81 |
| Muted text on paper | 6.30 | 7.69 |
| Muted text on sheet | 7.11 | 6.95 |
| Muted text on inset | 5.78 | 6.01 |
| Button text on ledger green | 7.81 | 8.65 |
| Button text on hover | 10.08 | 10.71 |
| Ledger green text (links, secondary buttons) on sheet | 7.59 | 7.47 |
| Ledger green text on paper | 6.73 | 8.27 |
| Focus ring on paper / sheet | 6.73 / 7.59 | 10.25 / 9.25 |
| Control border (`--color-border-strong`) on sheet / paper | 3.89 / 3.45 | 4.01 / 4.45 |
| Likely spam tag text on its tint | 5.37 | 7.23 |
| Likely genuine tag text on its tint | 6.12 | 8.04 |
| Needs review tag text on its tint | 6.91 | 8.32 |
| Success text on its tint | 6.47 | 6.84 |
| Error text on its tint | 5.37 | 7.23 |
| Spam / warning / success text on sheet | 6.44 / 7.72 / 7.59 | 7.59 / 9.55 / 7.47 |
| Chart spam mark on sheet | 4.91 | 5.26 |
| Chart genuine mark on sheet | 5.16 | 5.76 |
| Chart review mark on sheet | 5.28 | 7.88 |
| Not-reviewed slice on sheet | 3.89 | 4.01 |
| Review, spam, genuine bars on the band fill | 4.09, 3.80, 3.99 | 5.07, 3.38, 3.71 |
| Band edge rule on sheet / on band fill | 5.28 / 4.09 | 7.88 / 5.07 |
| Score needle on band fill / on track | 11.63 / 12.23 | 8.04 / 10.81 |
| Axis labels on sheet | 7.11 | 6.95 |
| Text over the band fill (ink / band text) | 11.63 / 5.97 | 8.04 / 6.14 |
| Toast text (sheet colour on ink) | 15.04 | 12.50 |

Hairline rules between rows (`--color-border`) are decoration, not a control boundary, so they are
not held to 3:1; every control that needs a visible edge uses `--color-border-strong`.
