# UI and layout

Read this before changing a shared UI component, a design token, a font, the stacking layers, the viewport utilities or the md-and-up app shell.

## UI Components

Built on shadcn/ui (Radix UI + Tailwind, `new-york` style, the unified `radix-ui`
package). Components live in `src/components/ui/`. Use `cn()` from `src/lib/utils`
for conditional class merging.

Tailwind 4 is CSS-first: every token lives in `@theme` in `src/app/globals.css`.
There is no `tailwind.config.ts`.

**The palette is the original teal one (ADR-0022, amending ADR-0006).** The
colour tokens in `globals.css`'s first `@layer base` (`:root` light, `.dark`
dark; dark is the default theme) are the palette of commit `9661a38`, written
in oklch: each original HSL value converted per CSS Color 4. Tokens with no
twin there follow fixed rules: `--surface` = card, `--surface-elevated` =
popover, `--primary-muted` = primary `/ 0.12`, `--info` = primary,
`--chart-1..5` = primary, success, warning, destructive, muted-foreground, and
`--border-strong` is its own pinned value. The dark shadows, `--shadow-glow`
and the `gradient-mesh` stops are the original ones too.
`src/app/globals-palette.test.ts` pins all of it — every token, light and
dark, within 1.5/255 per sRGB channel, plus the browser `themeColor` in
`layout.tsx` — and its `canonicalOklch()` is the only source of the oklch
numbers: never convert by hand. A value changes only with an ADR. The CV
preview's print colours (`neutral-*`/`blue-700`) and the categorical colours
(seniority badges, admin charts, agenda urgency) are not tokens and stay.

**`cn()` and custom utilities.** `shadow-card` and `shadow-elevated` are custom
`@utility` rules, so stock tailwind-merge does not know they are shadows and
would keep BOTH sides of an override — leaving the loser to win on stylesheet
order. `src/lib/utils.ts` registers them in the `shadow` group via
`extendTailwindMerge`. **Any new custom `@utility` that competes with a built-in
Tailwind group must be registered there too**, or overriding it will silently do
nothing.

`h-viewport`, `min-h-viewport`, `max-h-scrollport` and
`max-h-editor-scrollport` (see **Stacking contract** below) are registered the same
way, in the `h`, `min-h` and `max-h` groups. The last two are SIBLINGS in one
group on purpose: leave either out and `cn("max-h-scrollport",
"max-h-editor-scrollport")` keeps both, and the winner is whichever `@utility`
`globals.css` declares last rather than the one the caller wrote last.

Registering a utility in one group also takes it OUT of the group it was falling
through to. `shadow-card`/`shadow-elevated` used to land in `shadow-color`, so a
`shadow-<color>` class no longer conflicts with them. Nothing in `src/` uses a
shadow-color class today; if one is ever added, a later `shadow-card` will not
override it.

**`SheetContent` props (applika-only, kept across the new-york regeneration):**

- `hideClose` — suppress the default X button when the panel owns its own
  Cancel/Submit footer.
- `size?: "form" | "wide" | "nav"` — the width/padding preset, default
  `"form"`. `"form"` is `w-full p-6 sm:max-w-2xl`, the wide form panel most
  sheets in the app use; `"wide"` (AC6, R-039) is the same panel up
  to `sm:max-w-4xl` — today only the application create/edit sheet
  (`application-form-sheet.tsx`) asks for it; `"nav"` is
  `w-[17rem] gap-0 p-0 sm:max-w-[17rem]`, the mobile navigation panel. The
  preset is applied AFTER `className`, so a caller cannot widen or pad a sheet
  from the outside — add a preset here instead.
- **A sheet's title can be shown larger than the default** by passing a class
  straight to `SheetTitle` (it forwards `className`, unlike the width preset
  above) — `application-form-sheet.tsx` passes `font-display text-xl` (AC7,
  R-040) on top of the base `font-semibold`. The words themselves ("New
  Application" / "Edit Application") are unchanged — `e2e/cv-builder.spec.ts`'s
  "Edit Application" assertion still matches them.

**`components/ui/radio-group.tsx`** is the shadcn `new-york`
RadioGroup with ONE applika-only change: the unchecked ring is
`border-muted-foreground`, because the stock `border-input` is 1.3:1 against
the card and fails the 3:1 non-text contrast. Keep it when regenerating. Its
`RadioGroupItem` takes its name from `aria-labelledby` in the job start
dialog; drive it with a click or `.check()` in Playwright (arrow keys move
focus but do not check a Radix radio there).

**`components/ui/checkbox.tsx`** is the shadcn `new-york` Checkbox with the
same ONE applika-only change as `radio-group.tsx`: the unchecked border is
`border-muted-foreground` (3:1 on the dialog/card background, WCAG 1.4.11)
instead of the stock `border-input`. Keep it when regenerating. `ui/label`
dims through `peer-disabled`, so put the label as a LATER SIBLING of the box
(a `grid-cols-[auto_1fr]` `FormItem`: box, label, description in
`col-start-2`), never wrapped apart from it. Outside a `<form>` Radix renders
no hidden input, so the value must live in react-hook-form through a
`FormField`; `onCheckedChange` yields a `CheckedState`, coerce with
`checked === true`.

**`components/ui/tabs.tsx`** is the shadcn `new-york` Tabs, unmodified from the
registry except for one applika-only `variant` on `TabsList`/`TabsTrigger`:
`"line"` — a full-width bar on a hairline (`border-b border-border`) with the
active tab's underline covering it, instead of the default `"default"`'s
pill-shaped `bg-muted` group. `applications-page.tsx`'s Applications | Drafts
tabs (see [Application drafts](drafts-and-application-form.md#application-drafts-srccomponentsapplication-drafts-prd-0010)) is `variant="line"`'s first caller;
default a new caller to it unless it specifically wants the pill look
`VisibilityFilter` (a hand-rolled segmented control, not this component) uses.

**Fonts.** `font-display` is the heading family (Inter, self-hosted via
`next/font`); `font-numeric` is the `@utility` in `globals.css` that switches a
run of digits to JetBrains Mono with tabular, slashed-zero figures. Use
`font-numeric` for headline metrics, counts and table numbers so columns line
up; use `font-display` for headings and titles. Never mix the two on one element.

**An `overflow: hidden` on a STATIC ancestor clips nothing.** An absolutely
positioned element whose containing block lies outside that ancestor escapes
the clip entirely — it is left out of `body`'s scrollable overflow, counted in
`<html>`'s, and stretches the DOCUMENT to its own offset. That is a second
scrollbar over a page of dead background, and it is why the shell root
(`app-shell.tsx`) and `CvSelectField`'s wrapper carry `relative`: **Radix
`Select` renders a visually hidden native `<select>` at `position: absolute`**
beside every trigger, and nothing positioned it. `position: relative` with
`z-index: auto` creates NO stacking context, so the table below is untouched —
but a `z-*`, `isolate`, `transform` or `filter` on the shell root WOULD create
one and trap the `z-50` portal layer under the shell. Any new full-viewport
shell needs the same `relative`.

**Stacking contract.** Layers, lowest first. Keep new chrome inside it:

| z      | layer                               | members                                                                                         |
| ------ | ----------------------------------- | ----------------------------------------------------------------------------------------------- |
| `z-30` | in-column sticky chrome             | the shell `Header`, `CvEditorFooter`; below md the phone back bar (`phone-shell.tsx`)           |
| `z-40` | fixed/sticky page chrome, no portal | `LandingHeader`, `CookieConsent`; below md the phone tab bar, the FAB and `.ph-bar` (phone.css) |
| `z-50` | the Radix portal layer              | Sheet overlay/content, Dialog, DropdownMenu, Popover, Tooltip, Sonner, `PhoneSheet` (scrim too) |

Below md the phone chrome sits in the `z-40` layer with `CookieConsent`, which
is rendered after it and so covers the tab bar until "Got it" (the owner's
choice: the notice floats on purpose). Phone sheets are Radix Dialogs in the
portal layer, above every bar. `PhoneShell`'s root is `relative` with no
`z-*`, `isolate` or `transform`, exactly as `AppShell`'s.

`CookieConsent` MUST stay at `z-40`. It is rendered after `children` in
`root-providers.tsx`, so at `z-50` it ties with the sheet and wins on document
order — which floated it over the open mobile navigation menu.
`e2e/shell-responsive.spec.ts` hit-tests this with real geometry.

**`CookieConsent` floats over the page, on purpose.** It is a bottom-right
card (`fixed right-4 bottom-4`) and reserves no space: the owner's decision
over the earlier full-width bar. Until the user clicks "Got it" it covers
whatever sits in that corner — an in-page `sticky bottom-0` footer included —
because the user is meant to see it and consent. Do not "fix" that by
reserving space or moving it out of the way. Nothing writes
`--cookie-notice-height`, so it is always `0px` and the `h-viewport` /
`min-h-viewport` / `max-h-scrollport` / `max-h-editor-scrollport` utilities
reduce to their `100dvh` arithmetic; keep using them instead of `h-dvh`,
`h-screen` or `min-h-screen` on a full-viewport shell.

**`h-viewport` is the shell; `max-h-scrollport` is the `<main>` inside it.**
They differ by `--app-header-height`, because the shell `Header` is `main`'s
SIBLING and sits above it. Anything sized to fill the SCROLLING region takes
`max-h-scrollport` — **unless it shares that scrollport with a `sticky
bottom-0` footer, in which case it takes `max-h-editor-scrollport`; see the
paragraph below, and note that the CV editors' sticky preview pane is that
case.** Reaching for
`100dvh` there measures the wrong box, overshoots by exactly the header, and
ends in a hand-tuned constant subtracting the difference back off; that is the
bug PRD 0007 fixed in the CV preview. `--app-header-height` is declared once in
`globals.css` and `header.tsx` sizes itself from it, so the two cannot drift.
It is only true at `md` and up, where the header is one row — which is also the
only place anything sticks.

**`max-h-editor-scrollport` is the scrollport minus the CV editor's own submit
row**, and it is what a column sharing a scrollport with a `sticky bottom-0`
footer must take. `CvEditorFooter` (`base-cvs/cv-editor-footer.tsx`) is that
row — shared by `BaseCvEditor` and `TailoredCvEditor` so the two cannot drift —
and it is the SECOND bottom-anchored element in the app that reserves its own
height. Like `CookieConsent` it measures itself with a `ResizeObserver`,
publishes `--cv-editor-footer-height` on `<html>` while mounted, and REMOVES the
property on unmount — an editor off screen reserves nothing, and a read-only CV
copy with no `actions` mounts no footer and reserves nothing either. Measured
rather than hardcoded because the row is `flex-wrap` and its `actions` slot
varies by caller; every width the e2e suite exercises lands on one 61px row, so
the wrap is a capacity of the layout rather than something the suite
demonstrates — which is the point, since a constant would be right until the
first caller that wraps.

**It assumes ONE mounted editor.** `--cv-editor-footer-height` is a single
global slot with last-writer-wins and first-unmounter-clears semantics, so two
`CvEditorFooter`s on screen at once would leave it wrong or cleared while one is
still visible. That is unreachable today — one editor per route, and
`TailoredCvEditor`'s two branches are mutually exclusive — but unlike
`CookieConsent`, which is a singleton by construction, this is a shared
component anyone could drop in twice. Keep it to one per screen.

**The two reservations compose; they do not double-count.**
`--cookie-notice-height` is chrome pinned to the VIEWPORT, OUTSIDE `main`, and
is already reserved by `body`'s `padding-bottom`. `--cv-editor-footer-height` is
chrome pinned INSIDE `main`, which `body` knows nothing about. They subtract
different things, so `max-h-editor-scrollport` takes both, once each, and
collapses to exactly `max-h-scrollport` when no editor is mounted (the property
is unset and the `0px` fallback applies). Drop either subtraction and something
lands under something: without the cookie one the pane runs past the bar,
without the footer one the pane's last band — the preview's `<figcaption>`,
carrying the layout notice — ends UNDER the submit row. That was the PRD 0007
defect and it was total at `md` and up: on `/cvs/editor?id=` the export button's
own copy of the notice survived in the footer, but `/cvs/new` has no export
button, so the caption was the ONLY copy on screen and none of it was visible.
`e2e/cv-builder.spec.ts` hit-tests the caption's own centre on BOTH routes with
`elementFromPoint` — jsdom reports every height as zero, so the geometry is not
provable anywhere else.

## App shell

Every signed-in page renders inside `AppShell`
(`src/components/layout/app-shell.tsx`). At md and up it is the rail shell
below, which owns the mobile-menu and feedback state and hoists a SINGLE
`FeedbackDialog`. Below md it returns `PhoneShell` instead (ADR-0027; see
[Phone shell](phone-shell.md)). Either way it renders `McpPromoBanner` (the Applika
MCP announcement, an internal link to `/mcp`, dismissed once per browser under
`applika.mcp-banner-dismissed`) and the content
container itself, so no page component renders one — including the pages that
do NOT want it. At md and up the banner is on every page; below md on Today
only (`MCP_BANNER_PATH`, `/dashboard`). The md-and-up `Header` holds the
`leading` slot at the left (the cycle selector, `AppShell`'s) and, at the
right, the page's `actions`, the agenda button, the theme toggle, the
language toggle, then the `md:hidden` `UserMenu`.

- **The width opt-out lives in `src/components/layout/content-width.ts`**, not
  as a prop, and comes in TWO forms. The container carries
  `data-slot="app-content"` and `data-width="full"|"reading"` — assert on
  that, never on the classes.
  - **By PATH**, for a route that is full width in every state:
    `isFullWidthPath(activePath)` checks `FULL_WIDTH_PATHS`, today
    `/cvs/new` and `/cvs/editor` — the owner: "also, use the full page width
    for this page". Matched on the same `activePath` the nav is
    matched on, tolerates the trailing slash the static export serves, and is
    deliberately kept OUT of `nav.ts`: these are not nav entries, and
    `PRIMARY_NAV` is pinned at nine (with `jobs` and `cvs`) by
    `e2e/shell-responsive.spec.ts`.
  - **By CONTENT**, for a route that is full width only while one surface is
    on screen: `/applications/cv` left `FULL_WIDTH_PATHS` (PRD 0007) — the
    owner: "only full width when we have a cv copy to the application" — and
    the page instead renders `<FullWidthContent />` (a component that renders
    `null`) from the SAME branch as the surface that wants the width, so the
    two mount and unmount together. `AppShell` provides a
    `FullWidthRequestProvider`; `FullWidthContent` asks it, in a
    `useLayoutEffect` so the shell re-renders BEFORE paint — the surface never
    shows a frame in the reading column. The request is COUNTED, not a
    boolean (`useFullWidthRequests`): React Strict Mode remounts every effect,
    and one marker leaving must not release the width another still holds.
    `application-cv-page.tsx` renders it ONLY in its editor branch (both the
    editable and the read-only editor — `readOnlyReason` does not branch the
    `return` there, so one marker covers both); the picker, in every one of
    its states (loading, error, empty, list, read-only), and every state
    before it (no application, loading, error) stay in the reading column.
    `FullWidthContent` is a no-op — renders `null`, requests nothing — when
    mounted outside `AppShell`.
  - `isFullWidthPath` and `FullWidthContent` compose: `isFullWidth =
isFullWidthPath(activePath) || fullWidth.requested`.
- The opt-out only works because the container is rendered HERE. A page that
  rendered its own would cap the width again from the inside.

- Nav entries live in `src/components/layout/nav.ts`.
  `navItemsFor(isAdmin, features, { hasReportsBadge })` drops an entry whose
  `feature` key the caller lacks, drops Reports without a recorded membership
  badge (see [Beta features](jobs-and-beta-features.md#beta-features-prd-0013)) and appends the `/admin` entry, which is deliberately kept OUT of `PRIMARY_NAV` so
  a non-admin render can never leak it. `isNavItemActive` matches `exact` items
  on the pathname only, and everything else on `href` or `href + "/"` — the
  trailing slash is what stops `/reports` lighting up a `/report` entry.
- The ACTIVE entry is marked with `aria-current="page"` and nothing else.
  `sidebar-nav.tsx` owns it.
  Assert on that, never on a class.
- **`md` (48rem) is the only layout switch.** At or above it: a fixed `w-60` rail
  and a one-row `h-14` header, with the account menu in the rail footer
  (`variant="card"`). Below it the [phone shell](phone-shell.md) renders instead.
- Accessible names the md-and-up tests depend on: `Applika.dev home`, the
  `Primary` navigation landmark, and `Open account menu` — which the `card`
  variant extends to `Open account menu for <username>`, because the username
  is its VISIBLE label and WCAG 2.5.3 requires the accessible name to contain
  it. Playwright's `getByRole(..., { name })` is a substring match, so both
  variants match `"Open account menu"`; Testing Library's is exact, so a
  vitest locator needs the full string or a regex.
- The group divider (`System`) is NOT `aria-hidden`: with the old amber
  treatment gone it is the only thing marking the Admin entry as privileged.
  Grouped entries point at it with `aria-describedby`, which describes without
  renaming — `admin-gating.spec.ts` asserts the name is exactly `Admin`.
