# AGENTS.md

The web app of Applika.dev, a job application tracker: a **Next.js 16 App Router** static export (`output: "export"`) with React 19, Tailwind 4 (CSS-first, no `tailwind.config.ts`), shadcn/ui `new-york`, TanStack Query 5, React Hook Form + Zod and `next-intl` (`en`, `pt-BR`). It calls the FastAPI backend in `../backend/` (port 8000, its own [`AGENTS.md`](../backend/AGENTS.md)) with HTTP-only JWT cookies.

## Commands

pnpm only (`packageManager` is pnpm 10): `pnpm dev` (port 8080), `pnpm build` (the static export), `pnpm start` (serves it), `pnpm test` or `pnpm test src/path/to/file.test.ts`, `pnpm test:watch`, `pnpm lint`, `pnpm lint-fix`, `pnpm format`, `pnpm format:check`, `pnpm typecheck`.

**The gate.** A PR to `develop` is ready only when the whole chain is green (`.claude/rules/quality-gates.md`): `make leaks` in `applika/` first, then `pnpm lint && pnpm prettier --check . && pnpm tsc --noEmit && pnpm test && pnpm build`. CI runs these five and `scripts/e2e.sh`. `pnpm lint` is clean: warnings do not fail the gate, errors do, and a change adds no warning. E2E runs only through `./scripts/e2e.sh` (or `make e2e-gate` from `applika/`): `pnpm e2e` on its own will NOT work, it lacks the `E2E_*` variables the script exports after seeding ([testing](docs/agents/testing.md)).

## Rule: keep desktop and mobile support

**Every change to the web app keeps both layouts working: desktop at `md` (768px) and up, the phone layout below it.** Signed-in pages switch on `useIsPhone()` after every hook; public pages render two trees switched by CSS. Before writing UI code, read [`docs/responsive-patterns.md`](docs/responsive-patterns.md) and [`docs/agents/phone-shell.md`](docs/agents/phone-shell.md). A new page or component ships its phone layout from its own design; test both widths (unit tests with `mockPhoneViewport()`, an E2E case for a new phone screen). A UI change that breaks or skips either layout is not done.

## Rules that override habit

- `useSearchParams()` only under the `<Suspense>` boundary of the shell `page.tsx`: `output: "export"` fails the build otherwise ([routing](docs/agents/routing.md)).
- Never `router.replace()` / `router.push()` to the same path (a no-op here): use `window.history.replaceState` / `pushState`.
- All JSX text comes from `src/i18n/messages/en.json` and `pt-BR.json`; `react/jsx-no-literals` is an `error` ([i18n](docs/agents/i18n.md)).
- An API error becomes words only through `src/lib/api-error-message.ts`. **Never read `response.data.detail` directly.**
- A new user-facing feature starts in beta: a `FeatureKey`, `FeatureGate`, `useHasFeature`. The API is the rule; the web only hides ([beta features](docs/agents/jobs-and-beta-features.md#beta-features-prd-0013)).
- Dates: `DatePickerInput` for a day, `MonthYearInput` for a CV month+year, never `<input type="date">`. Forms: React Hook Form + Zod; watch a field with `useWatch`, never `form.watch()` ([architecture](docs/agents/architecture.md)).
- Tests assert on words, roles, `data-slot` hooks and `aria-current`, never on classes.
- New chrome stays inside the z-30 / z-40 / z-50 stacking contract; a full-viewport box uses `h-viewport`, never `h-screen` ([UI and layout](docs/agents/ui-and-layout.md)).
- Port a NAMED design or source WHOLE, never a prose subset.
- **Git**: plain `git` via the shell (there is no Git MCP). Conventional commits with no ticket key (`feat(frontend): ...`), branch from `develop`; the owner merges into `develop` (`.claude/rules/branches-and-commits.md`).
- **shadcn/ui**: add or compose primitives through the CLI and fetch the canonical docs before using a pattern; do not hand-roll what the registry has. Context7, when available, for library docs.

**Keeping these docs current.** A change updates the topic file that owns its subject (and `docs/responsive-patterns.md` when a pattern changes) in the same commit; a new subject gets a new file and a line below. No history, no ephemeral notes, nothing the code already says.

## Topic files

- [Architecture](docs/agents/architecture.md): before changing providers, the service layer, state, forms, date inputs, Docker or the backend contract.
- [Routing](docs/agents/routing.md): before adding a route, a redirect, a `?query=` page or the return-to.
- [i18n](docs/agents/i18n.md): before putting words on screen, adding an error code or touching the language switcher.
- [UI and layout](docs/agents/ui-and-layout.md): before changing a shared component, a token, the stacking layers, the viewport utilities or the md-and-up shell.
- [Phone shell](docs/agents/phone-shell.md): before changing anything below md.
- [Auth and sign-in](docs/agents/auth-and-sign-in.md): before changing sign-in, the session refresh, `/login`, `/welcome`, the membership badge or the Reports gate.
- [Profile, Devices and MCP](docs/agents/profile-devices-mcp.md): before changing `/profile`'s tabs, the devices list or MCP tokens.
- [Master CVs](docs/agents/master-cvs.md): before changing the master CV editor, its preview, the PDF export or CV dates.
- [Tailored CVs](docs/agents/tailored-cvs.md): before changing an application's CV copy, tailoring, the CV fit or the diff.
- [Timeline, stage reports and agenda](docs/agents/timeline-reports-agenda.md): before changing an application's timeline, closing, stage reports or the agenda.
- [Application drafts and the application form](docs/agents/drafts-and-application-form.md): before changing the new-with-CV draft, the form sheet or the pickers.
- [Company page and platform insights](docs/agents/companies-and-insights.md): before changing company pages, `/companies` or platform insights.
- [Job board and beta features](docs/agents/jobs-and-beta-features.md): before changing the job board or any beta gate.
- [Admin](docs/agents/admin.md): before changing an `/admin` page.
- [Testing](docs/agents/testing.md): before writing a test or running E2E: helpers, the real stack, the fake Borderless.
- [E2E specs](docs/agents/e2e-specs.md): before changing a spec, or a screen a spec walks.
