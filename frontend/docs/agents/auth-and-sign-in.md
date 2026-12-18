# Auth and sign-in

Read this before changing sign-in, the session refresh and its errors, `/login`, `/welcome`, the membership badge, the Reports gate or the Profile's GitHub restore.

## Auth & Token Refresh

Sign-in is Borderless's own OpenID Connect sign-in, started by the
"Continue with Borderless" button at `/login` (ADR-0026; see [Sign-in,
welcome, membership badge](#sign-in-welcome-membership-badge-adr-0024-adr-0026)); there is no GitHub sign-in and no password anywhere in
the web. Authentication uses HTTP-only JWT cookies that the API's callback
sets; the web never sees a code, a state or a token. Token refresh is handled via **polling in AuthContext** (not via Axios interceptor):

- Polls `services.auth.refresh()` using React Query's `refetchInterval`
- **10-minute interval** when authenticated
- **30-second interval** on failure (for reconnection)
- Polls in background (`refetchIntervalInBackground: true`)

User profile is fetched separately via `useUserProfile()` only after auth succeeds.

**A 429 on either query is temporary, never a sign-out (R-019/R-024).**
The backend rate-limiter answers a refused request with `429` +
`Retry-After` (+ `X-RateLimit-*`, all CORS-exposed). `src/lib/rate-limit.ts` is
the single place that reads that shape — `isRateLimited(error)` (an axios
429), `retryAfterMs(error)` (the `retry-after` header, axios lowercases it, in
seconds x 1000, clamped >= 1000ms, falling back to 60000ms when missing/NaN)
and `rateLimitNotice(error)` (the 429's own `detail`, or `null`). It lives
outside `api-client.ts` for the same circular-import reason `blob-error.ts`
does. Both `AuthContext`'s refresh query and `useUserProfile()` pass
`retry: (n, e) => isRateLimited(e)` / `retryDelay: (n, e) => retryAfterMs(e)`
— a 429 is retried forever on the server's own wait and NEVER settles the
query into `isError`, so a cached session stays `isAuthenticated` and a cold
load stays `isLoading` (never redirected to `/login` by
`(protected)/layout.tsx`) instead of being signed out. Any other error keeps
today's behaviour: no retry, straight to `isError`. Do not change the 401
interceptor in `api-client.ts` for this — it is unrelated to the refresh
query's own retry.

**A 503 is temporary too (ADR-0019 "fail closed").** When the API
cannot reach Redis it refuses every signed-in request (and `/auth/refresh`)
with `503 {"detail":"Session service unavailable"}` + `Retry-After: 5`. That
is the session STORE being down, not the session ending, so it must never
sign the web out. `isTemporary(error)` (429 or 503) is what both queries
retry on; `retryAfterMs` reads `Retry-After` for both, falling back to 60s
for a 429 and 5s for a 503. `isRateLimited`/`rateLimitNotice` stay 429-only.
In the 401 interceptor, a refresh that answers 503 rejects the original call
with that 503 (a temporary error to every caller), never a sign-out; only a
401 from `/auth/refresh` really ends the session. Other queries show the
503's `detail` through `getApiError`. The interceptor skips `/auth/*` on a
401 (a failed refresh must not refresh) EXCEPT `/auth/github/restore`, an
ordinary signed-in call that refreshes and replays like any other.

**AUTH-1049: Borderless refused applika's grant (ADR-0026).** The API then
ends every web session of the user and answers that session's
`GET /auth/refresh` with `401 {"code": "AUTH-1049"}`, clearing both cookies.
Two places can see that refusal: `AuthContext`'s poll (its query error) and
the 401 interceptor (a request answered 401, then the refresh it tried).
`src/lib/session-ended.ts` is the one place that reads it:
`grantEndedCode(error)` (a 401 with code AUTH-1049, else `null`),
`recordRefusedRefresh(error)` (the interceptor's catch; anything but
AUTH-1049 is ignored) and a tiny external store (`refusedRefresh()`:
`{code, at}` or `null`) that `AuthProvider` reads with
`useSyncExternalStore`. `useAuth().sessionEndedCode` is that code from either
path; while it is set the session is not authenticated and not loading, and
`(protected)/layout.tsx` sends the page to `signInPathFor(code)` —
`/login?error=AUTH-1049` — so the sign-in page shows the words. Every other
signed-out visit keeps the plain `/login`: the user's OTHER web sessions get
AUTH-1002, then AUTH-1015 on refresh (a dead refresh value names no
session, so the API cannot say why). A full page load starts with an empty
store, and `AuthProvider` ignores the recorded refusal once a refresh
succeeds after its `at` (the user signed in again in another tab).
`useAuth().logout(redirectTo = "/")` ends this session and navigates there;
"Sign in again" passes `/login`.

## Sign-in, welcome, membership badge (ADR-0024, ADR-0026)

The owner (PRD 0018): "As an applika user who belongs to the Borderless
community, I want to sign in to applika with my Borderless email and password
instead of GitHub, so that my BASE or PSP membership shows up as a badge on my
account and gives me access to the biweekly reports." Since ADR-0026 and
PRD 0020 the sign-in is Borderless's own OpenID Connect sign-in, applika a
confidential client from its server: the web shows one button and never asks
for, holds or sends a password, a code, a state or a token. GitHub sign-in
and Discord linking are gone; nothing in `src/` calls `/auth/github/login` or
`/auth/link/discord`. Not behind a beta gate (ADR-0024 §9, ADR-0026).

- **`/login`** (`app/login/page.tsx` Suspense shell, `login-page.tsx`) is the
  presentational `SignInScreen` (`components/auth/sign-in-screen.tsx`):
  **option A at md and up and option C below md** (the owner: "mudar a tela
  de login do desktop de como é hoje para a opção A do artefato v3, apenas a
  versão de desktop, a verão mobile se mantem como na opção C, apenas
  adicione o icone da borderless no botão "continue with borderless" como
  exemplifica na opção A"; option A is `signin/A_Desktop` of the frozen V2
  artifact). Both trees are mounted and CSS shows one (`md:hidden` /
  `hidden md:flex`), so there is no hydration mismatch.
  `main[data-slot="sign-in-phone"]` is `signin/C_Mobile` (the glow, the
  Applika app icon 104 with the Borderless badge
  `[data-slot="sign-in-badge"]`, which is in this tree only, eyebrow
  "applika × Borderless", h1 "One account for your whole job search", lead
  "Sign in with Borderless. It confirms it's you and sends you back here.",
  the CTA h56 "Continue with Borderless" (its mark at 20px), and the account link "I don't have a Borderless
  account" at the bottom). `[data-slot="sign-in-desktop"]` is A_Desktop
  whole: the mesh (`.ph-a-mesh`) and the dots (`.ph-dots`) fill the root,
  `main.ph-a-main` centres one 448px card (`.ph-a-card`: padding 40,
  radius 24) holding the Applika tile, the dashed link mark and the
  Borderless tile (`[data-slot="sign-in-tiles"]`, `.ph-a-tile`,
  `.ph-a-link`, decorative), h1 "Sign in to applika" (`.ph-a-h1`, always),
  the lead "Use your Borderless account. Borderless
  confirms it's you and sends you back here." (`optionA.lead`), the states,
  the 48px CTA "Continue with Borderless" (`.ph-a-cta`), a `Separator`, and
  "No account yet? Create a Borderless account" (`.ph-a-foot`,
  the link `.ph-a-signup`; `optionA.noAccount` with a `<link>` tag). Below
  828px (`@media (max-width: 51.74rem)`, 2 × (224 + the pair's 166 + 24)),
  where the pair can stand over the card, `.ph-a-main` gets `padding-block:
  76px` (pair top 20 + 36 + 20, symmetric, so the card stays centred and a
  phone in landscape, 812×375, scrolls to the button); from 828 up the
  board's centring holds (1280×450 does not scroll). Equal to the board at
  1440×900. Gone with C_Desktop: `AppIconWithBadge large`, `.ph-c-side*`,
  `.ph-feat`, `.ph-c-main`, `.ph-c-headline`, the `clamp()` block,
  `optionC.about` / `feat*` and `PhoneNewspaperC`. `ph-` classes style both
  trees (`.ph-app` on the root); the theme + language pair is mounted once
  outside both (see [i18n](i18n.md)). The Applika mark is `role="img"` "Applika";
  the Borderless images are `public/borderless-logo.png`
  (`BORDERLESS_BADGE_SRC`, the Borderless mark on a transparent ground,
  128×128) through `next/image` `unoptimized`: the phone badge `alt` "with
  Borderless" (`.ph-c-badge`: the tile's `--background`, 8px inset, no
  border), A's tile `alt` "Borderless" (14px inset), and the CTA's logo
  (`img[data-slot="sign-in-logo"]`, 18px on A, 20px on C via `.ph-c-logo`)
  `alt=""`, decorative. Both CTAs are Career Forge's outline button,
  `.ph-btn.ph-bl` (the `--background` fill, a 1px `--border`, the
  foreground words at weight 500, a 12px gap, `--muted` on hover), never
  `.ph-pri`.
  Each tree's lead describes its CTA (`aria-describedby`, an id per tree).
  The CTA is `[data-action="sign-in-borderless"]`, one per tree; the
  sign-up link (`[data-slot="create-borderless-account"]`, one per tree)
  opens `APP_CONFIG.borderless.signUpUrl` in a new tab (`rel="noopener
noreferrer"`, described by the sr-only "Opens in a new tab."). The button
  does `window.location.assign(services.auth.borderlessLoginUrl())`
  (`{apiBaseURL}/auth/borderless/login`, a top-level navigation: the API 307s
  to Borderless with PKCE S256, state and nonce, no `prompt`). It stays
  pending (`aria-disabled` + `aria-busy`, focus kept, opacity .75, the
  spinner in the logo's place and the label "Opening Borderless…" in both
  trees, plus ONE
  sr-only `role="status"` `[data-slot="sign-in-pending-status"]` with the
  same words) until the browser leaves;
  `login-page.tsx` resets it on `pageshow` with `event.persisted` (Back
  from Borderless restores the page from the bfcache). No `input` and no
  `form` on the page. `SignInLink` (`components/auth-buttons.tsx`) is a plain
  link to `/login`.
- **The callback comes back to `/login`** (`WEB_SIGNIN_URI`): signed in (the
  cookies are set; the page moves on with `router.replace`, `/welcome` while
  `user.github_restore.prompt` — the return-to waits — else
  `consumeReturnTo() ?? "/dashboard"`, `signedInLandingFor`) or with
  `?error=<code>`. The screen resolves
  `errors.<code>` itself through `useTranslations("errors")`, so the words
  follow a language switch; `en` is the API's `detail`, word for word.
  `SIGN_IN_ERROR_CODES` is an ALLOWLIST (AUTH-1003, 1005..1008, 1017, 1018,
  1046..1049, GEN-1005, all free of ICU arguments; AUTH-1019, the CLI login
  code, left it with the CLI, ADR-0028): a code from the URL
  never puts an arbitrary catalog sentence on screen, and anything else reads
  `errors.unknown` (`signInErrorKey`). A new code the API sends to `?error=`
  is added there. **The three states** sit under the lead in each tree:
  ready; pending; refused (the alert `.ph-signin-alert`, its code's words).
  A stale `cli` param is ignored (ADR-0028). Each tree has its own
  `[data-slot="sign-in-error"]`, always mounted with `role="alert"` and
  `data-code` (the shown key). **Focus on load lands
  in the VISIBLE tree** (`matchMedia(PHONE_QUERY)` picks it, never the
  hidden one): its alert box (`tabindex="-1"`) when there is an error, else
  its CTA. Tests scope every query to a tree's `data-slot` (vitest renders
  both; Playwright's role queries see the visible one, but a `data-slot`
  locator matches both — name the tree, e.g.
  `[data-slot="sign-in-phone"] [data-slot="sign-in-error"]`). A stale error
  with a live session moves on. "Sign in" is in the h1, the button and the AUTH-1049
  words: Playwright needs `exact: true`, and never `getByRole("alert")`
  (Next's route announcer is one too).
- **`/welcome`** (`(protected)/welcome/welcome-page.tsx`, `WelcomeScreen`) is
  the one-time choice of a new account: "Restore your data from GitHub"
  (`POST /auth/github/restore` → `window.location.assign(authorize_url)`; the
  server marks the prompt seen) or "Start fresh"
  (`POST /users/me/github-restore/dismiss`, the cached user drops `prompt`,
  then `consumeReturnTo() ?? "/dashboard"`). `(protected)/layout.tsx` sends
  every other page to `/welcome` while `user.github_restore.prompt`, and
  consumes no return-to meanwhile. An account that answered is sent from
  `/welcome` to the dashboard.
- **`user.borderless`** is `null` or
  `{status: "active" | "needs_reconnect", email, checked_at}` (`checked_at`:
  the last membership read). The API re-reads the membership at every
  sign-in and whenever its Redis access token is gone (about once an hour;
  at session refresh and at member-gated requests); the web just shows the
  result.
- **`membershipAccess(user)`** (`components/badges/membership-badge.tsx`) is
  the ONE rule: no recorded badge `none`; a badge counts (`held`) only while
  `borderless.status === "active"`, else `needs_reconnect` (Borderless refused
  applika's grant). `MembershipBadge` reads "BASE"/"PSP", `role="img"` named
  "Borderless BASE member" / "Borderless PSP member" (`purpose="label"` for a
  webhook's badge: plain text). Held, it shows in `user-menu.tsx` (the rail
  card beside the name, `sm`, wired to the trigger with `aria-describedby`;
  the menu label in both variants) and beside the profile h1 (`lg`, a
  sibling, never inside it). `needs_reconnect`: no chip, and the menu offers
  "Sign in again" (`[data-slot="sign-in-again-menu-item"]`, `onSignInAgain`,
  by default `useAuth().logout("/login")`).
- **Reports follow the badge.** `navItemsFor(isAdmin, features, {
hasReportsBadge })` lists Reports only with a recorded badge
  (`badges.length > 0`, held or not; administrators included).
  `badges/badge-gate.tsx` `BadgeGate` wraps `/reports` and `/reports/[day]`
  ABOVE the report hooks: `none` → "Reports are for Borderless BASE and PSP
  members" and why; `needs_reconnect` → h1 "Sign in again to open your
  reports", the API's AUTH-1050 words and a "Sign in again" button
  (`logout("/login")`), never a password form (the h1 takes focus when focus
  was lost); `held` → the reports. `hooks/use-repports.ts` queries are
  enabled only while held (`useHoldsReportsBadge`, a cache read of the user),
  and a report request answered **403 AUTH-1050** (list, detail or submit)
  runs `lockOnRefusedGrant`: the cached `["user","me"]` gets `borderless.status
  = "needs_reconnect"`, so the gate, the chip and the menu all flip at once.
  The API is the rule: 403 RPT-1001 (no live badge) / AUTH-1050 (a live badge
  while the grant is refused; RPT-1002 is retired).
- **Below md** `/reports` and `/reports/<day>` keep the same gate with
  `closed={renderReportsClosed}`: v2/Reports' closed layout (lock tile,
  today's words; `none` → "Visit Borderless" + "Sign in again",
  `needs_reconnect` → "Sign in again" alone). The gate stays above the
  report hooks: no report request without a held badge.

## Profile — GitHub restore and membership (`src/components/profile/`, ADR-0024)

- `GithubRestoreCard` ("Restore data from GitHub") renders only while
  `github_restore.available` (no GitHub identity on record);
  `hooks/use-github-restore.ts` `useStartGithubRestore` does the top-level
  navigation (409 → `getApiError` toast, 503 → "Restoring from GitHub is
  unavailable right now"). Its `pending` is `isPending || isSuccess` until the
  browser leaves.
- GitHub's callback 307s to `/profile?account=github&status=restored|
not_found|has_data|already_bound|error`. `profile-page.tsx` reads it once
  through a lazy `useState`, invalidates (everything on `restored`: the
  browser is now the OLD account; the user otherwise), and clears the URL
  with `window.history.replaceState(null, "", "/profile")` — never
  `router.replace()`, a no-op on the same path in this static export.
  `GithubRestoreNotice` words live in `github-restore-copy.ts`; `restored` is
  `role="status"`, the rest `role="alert"`.
- The held badge (a recorded badge while `borderless.status === "active"`)
  sits beside the profile h1. There is no confirm card and no password
  field: a `needs_reconnect` binding shows no chip, and the account menu
  offers "Sign in again".
- `UserProfileAvatar` uses the GitHub avatar only when `github_id` (a JSON
  number) is set; a Borderless-only account shows initials.
- Devices: `sign_in_method` `borderless` reads "Borderless in the browser";
  `github_web` stays for ended rows still listed.
