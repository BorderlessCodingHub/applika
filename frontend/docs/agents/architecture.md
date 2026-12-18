# Architecture

Read this before changing how the app is wired: the providers, the service layer, state, forms, the date inputs, the Docker build or the backend contract.

This is a **Next.js 16 App Router** frontend (static export) for Applika.dev — a job application tracker.

## Providers

Providers are split into two layers:

- **`RootProviders`** (`src/components/layout/root-providers.tsx`) — wraps the entire app in the root layout. Includes QueryClientProvider, `LocaleProvider` (inside the query client, above everything else, so Sonner toasts translate; see [i18n](i18n.md)), ThemeProvider, AuthProvider, TooltipProvider, and Sonner.
- **`ProtectedProviders`** (`src/components/layout/protected-providers.tsx`) — wraps protected routes only. Adds a nested AuthProvider for protected-scope auth state and `AgendaNotificationsProvider` (the agenda's sound alerts).

The `(protected)/layout.tsx` wraps children with `ProtectedProviders` + `SupportsProvider` + `CycleProvider`, redirects unauthenticated users to `/login`, and renders everything inside `<AppShell>` (see [App shell](ui-and-layout.md#app-shell)).

## Service Layer & DI

All HTTP calls go through typed service classes in `src/services/implementations/`. A singleton container at `src/services/services.ts` exposes them:

```typescript
import { services } from "@/services/services";
services.applications.getApplications();
services.companies.search(name);
```

The Axios instance in `src/lib/api-client.ts` handles cookie-based auth with `withCredentials: true`.

## State Management

- **Server state**: TanStack React Query with a 5-minute stale time and
  `retry: false` — **except** the auth refresh query and `useUserProfile()`,
  which retry a 429 or a 503 only (`isTemporary`, see [Auth & Token Refresh](auth-and-sign-in.md#auth--token-refresh))
- **Auth state**: `AuthContext` (wraps the entire app via `RootProviders`)
- **Supports data**: `SupportsContext` — shared lookup data (platforms only, since PRD 0008/ADR 0012: step and feedback definitions are gone, R-021) available via `useSupports()`
- **Feature state**: custom hooks in `src/hooks/` (e.g., `useApplications`, `useTimeline`)

Mutations always call `queryClient.invalidateQueries()` on success and show a
`sonner` toast on error — except where the screen already says it: the admin
catalog and report-webhook mutations take `{ toastError }`
(`AdminMutationOptions` in `hooks/use-admin.ts`), and the pages pass
`toastError: !isPhone`, because below md their sheets show the refusal in
place (said once). A mutation with a fixed error message shows the 429's
own retry text instead, when there is one: `toast.error(rateLimitNotice(error)
?? "Failed to …")` (R-025) — every toast already showing
`getApiError(error)` (which returns the `detail` unconditionally) needs no
change, since a 429's `detail` already flows through it.

## Forms

All forms use **React Hook Form + Zod**:

```typescript
const schema = z.object({ field: z.string().min(1, "Required") });
type FormValues = z.infer<typeof schema>;
const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { ... } });
```

- Show inline error messages below each field using `form.formState.errors.field?.message`
- Highlight invalid fields with `cn(error && "border-destructive focus-visible:ring-destructive")`
- Trigger validation on Select/custom inputs with `form.setValue("field", value, { shouldValidate: true })`
- Watch a form field (e.g. a discriminated union's `event_type`, `outcome`)
  with `useWatch` from `react-hook-form`, never `form.watch()`, in any form
  (React Compiler cannot memoize `watch()` safely) — see the timeline event
  form in [Application Timeline](timeline-reports-agenda.md#application-timeline-srccomponentstimeline)
  for the pattern.

## Date Inputs

**`DatePickerInput` for a day; `MonthYearInput` for a CV month+year, which never
has a day.**

**Always use `<DatePickerInput>` from `src/components/ui/date-picker.tsx`** — never `<input type="date">`.

The component avoids browser timezone off-by-one issues by parsing dates as local time. It accepts `value` as a `Date | string | undefined` and returns a `Date` via `onChange`.

**`<MonthYearInput>`** (`src/components/ui/month-year-input.tsx`) is the CV
period control. It is a MASKED TEXT input, not a calendar and not a pair of
selects: `MM/yyyy` on screen, ISO `YYYY-MM` through a value-callback
`onChange`, `""` while the value is empty, partial or impossible. One `<input>`
is deliberate — `getByLabel("Start").fill("02/2023")` has to drive it — and no
`Date` is ever constructed, so there is no timezone off-by-one. A half-typed
value is held on screen verbatim while it emits `""`; the draft/prop sync is
guarded on BOTH conditions, and simplifying it to one either wipes the draft or
loops on an unparseable stored value.

## Key Files

| File                                              | Purpose                                                                                      |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `src/services/services.ts`                        | Service DI container (single import point for all API calls)                                 |
| `src/lib/api-client.ts`                           | Axios instance with cookie auth (`withCredentials`)                                          |
| `src/lib/query-client.ts`                         | React Query configuration                                                                    |
| `src/contexts/auth-context.tsx`                   | Auth state + polling-based token refresh                                                     |
| `src/contexts/supports-context.tsx`               | Shared lookup data (platforms only — steps/feedbacks removed, R-021)                         |
| `src/components/layout/root-providers.tsx`        | Root-level providers (QueryClient, Locale, Theme, Auth, Tooltip, Sonner) and `CookieConsent` |
| `src/components/layout/protected-providers.tsx`   | Protected-route providers (nested AuthProvider, `AgendaNotificationsProvider`)               |
| `src/components/layout/app-shell.tsx`             | Signed-in shell: rail, header, feedback dialog; below md returns `PhoneShell`                |
| `src/components/layout/phone-shell.tsx`           | Phone shell: back bar, one `<main>`, tab bar, FAB, feedback dialog, `usePhoneShell`          |
| `src/components/layout/nav.ts`                    | Nav entries, `navItemsFor()` feature + admin filter, `isNavItemActive()`                     |
| `src/app/globals.css`                             | ALL design tokens (`@theme`) and `@utility` definitions                                      |
| `src/components/timeline/timeline-event-form.tsx` | The one event dialog: Add event, Edit event, and the row's Flag button's Close application   |

## Docker

The frontend is built as a static export and served via Nginx:

- **Dockerfile**: `docker/Dockerfile` — multi-stage build (Node 22 + Nginx 1.27, non-root user)
- **Nginx config**: `docker/nginx.conf` — SPA routing, gzip, static asset caching
- **Build arg**: `API_BASE_URL` is baked into the JS bundle at build time via `NEXT_PUBLIC_API_BASE_URL`
- **Build arg**: `BORDERLESS_SIGN_UP` becomes `NEXT_PUBLIC_BORDERLESS_SIGN_UP`, the "Create a Borderless account" link (`APP_CONFIG.borderless.signUpUrl` in `src/config.ts`; unset, the Borderless sign-up page)
- **Build env**: `NEXT_PUBLIC_SITE_URL` (`src/config.ts`, default `https://applika.dev`) is the site's origin, which a relative API base is resolved against for the MCP server address; the Dockerfile does not set it

```bash
docker compose up --build
```

The `docker-compose.yml` defaults `API_BASE_URL` to `http://127.0.0.1:8000/api` if not set in the environment.

## Backend Context

The backend is a FastAPI app in `applika/backend/` with its own [`AGENTS.md`](../../../backend/AGENTS.md). It runs on port 8000. Auth uses HTTP-only JWT cookies (`__access`). Borderless's OpenID Connect sign-in (`GET /auth/borderless/login` → Borderless → `GET /auth/borderless/callback`) is the only sign-in; GitHub is used once, to restore an old account's data (`POST /auth/github/restore`). See [`backend/AGENTS.md`](../../../backend/AGENTS.md) for backend-specific guidance.
