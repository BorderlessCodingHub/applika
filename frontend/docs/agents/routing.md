# Routing

Read this before adding or changing a route, a redirect, a page that reads `?query=` params, or the return-to after sign-in.

Route groups control access:

- `src/app/(public)/` — Unauthenticated pages under the landing layout: the home (`/`), `/cookie-policy`, `/mcp` and the `/cli` redirect
- `src/app/(protected)/` — Auth-guarded pages (dashboard, applications, profile, admin)

Each protected route has a thin `page.tsx` shell that renders a `*-page.tsx` component containing the actual logic.

`/login` lives at `src/app/login/`, OUTSIDE the `(public)` group, so it renders no landing header or footer. It is sign-in option A at md and up and option C below md, one "Continue with Borderless" button each, behind a Suspense shell (it reads `?error=`); `/welcome` is the one-time choice of a new account (see [Sign-in, welcome, membership badge](auth-and-sign-in.md#sign-in-welcome-membership-badge-adr-0024-adr-0026)).

An address no page owns (`/device` and `/cli/code` included) gets the home
page's document from `docker/nginx.conf` (`try_files … /index.html`, 200), at
the address asked for.

`/mcp` (`(public)/mcp/`, `mcp-page.tsx`, PRD 0023) is the public Applika MCP
page under the landing layout: what the server does, the apps it writes a
configuration for (header apps; claude.ai and ChatGPT wait), three steps, the
server address with Copy, the scopes and the controls, and "Create a token"
→ `/profile?tab=mcp` (a signed-out visitor signs in first and lands there:
`/profile` is a return-to path). Not gated (ADR-0028: "mcp will be released
to everyone, no beta gated"). The rail's footer links to it above the
account card (`sidebar.tsx`, `data-slot="sidebar-mcp"`, outside the nav
items, no `feature`). The server address is `APP_CONFIG.mcp.endpoint`
(`<NEXT_PUBLIC_API_BASE_URL>/mcp`, trailing slash trimmed; the page is
`APP_CONFIG.mcp.page`), never a fixed host. It switches by CSS like the other
public screens: below md 0023/McpPage (`PhoneMcp`, `[data-slot="mcp-phone"]`,
under `PhoneLandingHeader`), at md and up DeskMcpPage in
`[data-slot="mcp-desktop"]` (`hidden md:contents`, the layout's header and
footer); see [Phone shell](phone-shell.md#public-screens). `/cli` (`(public)/cli/page.tsx` +
`cli-forward.tsx`) is a client `router.replace("/mcp")` (static export: no
server rewrite), canonical `/mcp`, not indexed; it stayed when the CLI was
retired (ADR-0028).

Phone-only route (ADR-0027, PRD 0021):

| Route      | Shell                          | Component                                                    |
| ---------- | ------------------------------ | ------------------------------------------------------------ |
| `/account` | `(protected)/account/page.tsx` | `account-page.tsx` — the Account hub; md and up → `/profile` |

It is the only address the phone layout adds; every other screen keeps its
address at both widths. `/insights` is gone at every width (the owner,
2026-12-09): `(protected)/insights/page.tsx` is a client
`router.replace("/dashboard")`, and the Funnel and the Job platforms card are
on the dashboard (the Today board below md). `/insights/platforms` is one address at both widths
(`platform_insights`). At md and up `/account` `router.replace`s
(`useLeaveAtDesktop` in `hooks/use-is-phone.ts`: read from `matchMedia` in an
effect, never from the server snapshot, and again when the width crosses md
while the page is open) and renders nothing meanwhile.

**Return-to.** A signed-out visit to `/profile`
(`/mcp`'s "Create a token" → `/profile?tab=mcp`) makes
`(protected)/layout.tsx` store path + query in
`sessionStorage["applika:return-to"]` before `router.replace("/login")`; the
first authenticated protected render consumes it ONCE (removed before
navigating) and `router.replace`s to it — unless the sign-in page already
consumed it, or the account still owes its `/welcome` answer (then `/welcome`
consumes it). Only a same-origin path is followed
(`/x`, never `//host` or `/\host`). `src/lib/return-to.ts` owns the key, the
allowed paths (`/profile`) and the check; add a path there, not
in the layout.

**Search params under static export.** `output: "export"` FAILS THE BUILD on a
page that reads `useSearchParams()` outside a `<Suspense>` boundary. The shell
`page.tsx` owns the boundary and the `*-page.tsx` component reads the params —
see `src/app/(protected)/cvs/editor/`, which is the precedent for any future
`?query=` route.

Master CV routes:

| Route             | Shell                             | Component                            |
| ----------------- | --------------------------------- | ------------------------------------ |
| `/cvs`            | `(protected)/cvs/page.tsx`        | `cvs-page.tsx` — the gallery, delete |
| `/cvs/new`        | `(protected)/cvs/new/page.tsx`    | `new-cv-page.tsx` — create           |
| `/cvs/editor?id=` | `(protected)/cvs/editor/page.tsx` | `cv-editor-page.tsx` — edit          |

Application CV copy route:

| Route                  | Shell                                  | Component                                     |
| ---------------------- | -------------------------------------- | --------------------------------------------- |
| `/applications/cv?id=` | `(protected)/applications/cv/page.tsx` | `application-cv-page.tsx` — picker AND editor |

New application with CV, i.e. a draft (PRD 0010):

| Route                                 | Shell                                           | Component                                                         |
| ------------------------------------- | ----------------------------------------------- | ----------------------------------------------------------------- |
| `/applications/new-with-cv?id=&step=` | `(protected)/applications/new-with-cv/page.tsx` | `new-with-cv-page.tsx` — both steps, owns both forms and autosave |

Job board (PRD 0012) — see [Job board](jobs-and-beta-features.md#job-board-srccomponentsjobs-prd-0012):

| Route            | Shell                            | Component                                         |
| ---------------- | -------------------------------- | ------------------------------------------------- |
| `/jobs`          | `(protected)/jobs/page.tsx`      | `jobs-page.tsx` — list, filters in the URL, marks |
| `/jobs/view?id=` | `(protected)/jobs/view/page.tsx` | `job-view-page.tsx` — description, fit per CV     |

`?id=` is the APPLICATION's id, never the copy's. There is no nav entry: the
route is reached from the CV link on an application row, and
`e2e/shell-responsive.spec.ts` pins `PRIMARY_NAV` at nine entries for a user
with `jobs` and `cvs` and a Reports badge (Jobs right after Applications since
PRD 0012, CVs after it since PRD 0015, Companies for every user since
ADR-0033): eight with one of the two features, seven with neither — see
[Beta features](jobs-and-beta-features.md#beta-features-prd-0013).

**Every CV route is gated on `cvs` (PRD 0015):** `/cvs`, `/cvs/new`,
`/cvs/editor`, `/applications/cv` and `/applications/new-with-cv` each export
a `FeatureGate feature="cvs"` wrapper over an inner component, so without it
they render the app's "page not found" and send no CV or draft request. The
inner `jobs` checks on the last two stay.

**`/applications/cv?id=` is the reading column while it shows the picker, and
full width only once it shows the editor** — see [App shell](ui-and-layout.md#app-shell)
for the mechanism. `/cvs/new` and `/cvs/editor` stay full width in every
state, path-based, unchanged. Below md `/applications/cv?id=` is
v3/ApplicationCV, and its back bar "Application" returns to that
application, `/applications?focus=<id>` (`PhoneBackHref`; see [Phone
shell](phone-shell.md#the-shell) and [Tailored CVs](tailored-cvs.md#phone)).

**`/applications?focus=<application_id>` (R-011)** is how the
agenda card's note-row link opens the applications list with one row already
expanded. `applications-page.tsx` follows the same shell-owns-the-Suspense-
boundary/one-shot-read/`replaceState` shape as `cvs/editor` and
`profile-page.tsx`: `?focus=` is read once via a lazy `useState` initializer,
never an effect. Whether the id is IN the list is a value DERIVED every
render from `useApplications(selectedCycleId).filtered` — not stored in
state and not resolved from an effect — because `ApplicationItem`'s
`defaultExpanded` (`application-item.tsx`) only seeds that row's OWN initial
`isExpanded` on mount; a prop update to an already-mounted row would not
reopen it, so the match has to be known on the exact render that first mounts
the row (the one where `isLoading` flips to `false`), one render earlier than
any state set from an effect could deliver it. **`focusRowId` also carries a
`focusDone` guard**, set once the scroll+focus effect below actually runs:
without it, a row that gets hidden and shown again — a search/filter change,
a cycle switch, a background refetch — would recompute `focusRowId` as truthy
forever and re-steal scroll/focus on every remount. A found id drives a
`requestAnimationFrame`-guarded scroll of its `<li>` to the top of `<main>`
through `scrollIntoContainer` (`src/lib/scroll-into-container.ts`; `"auto"`
under `prefers-reduced-motion: reduce`) — **never `Element.scrollIntoView()`**,
which also scrolls the shell's `overflow-hidden` root once `<main>` runs out
of room and shifts the whole layout up, sidebar included, over a blank band —
gated (in the
effect's condition AND its dependency array) on `useApplications`'s own
`supports` becoming truthy — `ApplicationItem` returns `null` until
`useSupports()` resolves, so scheduling the `requestAnimationFrame` before
that is settled would find no `<article>` and, with `focusRowId` as the only
dependency, never retry; gating on `supports` instead makes the effect
RE-RUN the moment it arrives. This is the same "wait a frame, then re-query
by a stable data attribute" pattern `cv-removed-row.tsx`/`cv-changed-marker.tsx`
use, just re-armed by a real dependency rather than a one-shot deadline. A
separate, ref-guarded effect (Strict Mode's double-invoke included) fires the
SIDE EFFECTS exactly once: an id absent from the list — e.g. it belongs to an
archived cycle — shows the one-off notice "This application is not in the
cycle you are viewing." (`toast.info`, `richColors: false`, a fixed `id` so
Strict Mode cannot double it); either branch then clears the query string
with `window.history.replaceState(null, "", "/applications")` — never
`router.replace()`, a no-op here for the same reason `profile-page.tsx`
documents. **This effect also waits out `isError`**: a load FAILURE is
`isLoading: false` with an empty `filtered`, which without the guard reads
identically to "the id isn't in this list" and would show the false notice
on every failed load instead of leaving the resolution for a successful
retry.

**Below md `?focus=<id>` is the Application screen's address (PRD 0021).**
`ApplicationsPage` returns `PhoneApplicationsPage` below md and today's page
(`ApplicationsDesktopPage`, unchanged) at md and up; crossing md remounts
the other. The phone does NOT read `?focus=` once: it reads it on every
render through `useSearchParams` (the `jobs-page.tsx` precedent; Next keeps
it in sync with the History API) and mirrors it in state with the "adjust
state when a prop changes" pattern, so the back gesture works. A Pipeline
row's plain tap `pushState`s `?focus=<id>` (the row is a real link to that
address for a new tab); "Pipeline" goes `history.back()` when that tap
pushed it, else `replaceState(null, "", "/applications")` (opened from
Today, the Agenda or a link). Never `router.replace`/`router.push` on the
same path (a no-op here). The quick add opens a new application the same
way: `pushState` on `/applications`, `router.push` from anywhere else. The
list's scroll and the focus on the opened row come back with it. An id the
viewed cycle does not hold shows "This application is not in the cycle you
are viewing." as the screen's own card, not a toast; the URL keeps it.
