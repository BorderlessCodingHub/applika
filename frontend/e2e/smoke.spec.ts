import { expect, test, type Page } from "@playwright/test";

import { loginAs, type SeededRole } from "./support/auth";
import { expectAnswersLikeAnUnknownPage } from "./support/unknown-page";

/**
 * Page smoke suite (R-004, R-006).
 *
 * Opens every page of the app against the REAL stack and asserts it actually
 * rendered. Assertions are on VISIBLE TEXT and ARIA ROLES only — never on class
 * names, colours, CSS or screenshots — so this suite passes on today's look and
 * keeps passing after the visual upgrade repaints everything (S2/S3/S4).
 *
 * One data-driven table drives the whole suite: every route appears exactly
 * once, with the identities that may see it and its render assertion.
 */

/** `anon` drives the page with no session at all. */
type Visitor = SeededRole | "anon";

interface PageCase {
  /** Route as the browser requests it, relative to `baseURL`. */
  path: string;
  /** Identities that must be able to render this page. */
  visitors: Visitor[];
  /** Proves the page rendered, using visible text / ARIA roles only. */
  assert: (page: Page) => Promise<void>;
}

const heading =
  (name: string | RegExp, level?: number) => async (page: Page) => {
    await expect(page.getByRole("heading", { name, level })).toBeVisible();
  };

const PAGES: PageCase[] = [
  // ---- public ----------------------------------------------------------
  {
    path: "/",
    visitors: ["anon"],
    // The landing page's top heading is an h2; there is no h1 on it today.
    assert: heading("Manage your job search with clarity"),
  },
  {
    path: "/login",
    visitors: ["anon"],
    // The route lives at `src/app/login/`, OUTSIDE the `(public)` group, so it
    // renders no landing header. It is the Borderless sign-in (ADR-0026,
    // option A at this desktop width): one "Continue with Borderless" button,
    // no field at all, no GitHub sign-in.
    assert: async (page) => {
      await expect(
        page.getByRole("heading", { name: "Sign in to applika", level: 1 }),
      ).toBeVisible();
      await expect(
        page.getByRole("button", {
          name: "Continue with Borderless",
          exact: true,
        }),
      ).toBeVisible();
      await expect(page.locator("input")).toHaveCount(0);
      await expect(page.getByText(/GitHub/)).toHaveCount(0);
    },
  },
  {
    path: "/cookie-policy",
    visitors: ["anon"],
    // Verified against the merged page: it renders a real <h1>Cookie Policy</h1>
    // and it is the only h1 on the route — the `(public)` layout's header and
    // footer contribute no headings at all.
    assert: heading("Cookie Policy", 1),
  },
  {
    path: "/mcp",
    visitors: ["anon", "user"],
    // Public, under the `(public)` layout; the rail links here when signed in.
    // It replaced the applika-cli page (`/cli` forwards here, tested below).
    assert: heading("Applika in your AI assistant", 1),
  },

  // ---- signed-in -------------------------------------------------------
  {
    path: "/dashboard",
    visitors: ["user", "admin"],
    assert: heading("Dashboard", 1),
  },
  {
    path: "/applications",
    visitors: ["user", "admin"],
    assert: heading("Applications", 1),
  },
  {
    path: "/cvs",
    visitors: ["user", "admin"],
    assert: heading("CVs", 1),
  },
  {
    path: "/agenda",
    visitors: ["user", "admin"],
    assert: heading("Agenda", 1),
  },
  {
    path: "/cycles",
    visitors: ["user", "admin"],
    assert: heading("Cycles", 1),
  },
  {
    // ADR-0032, every user's since ADR-0033: the ranking and the search.
    // The company page needs an id; `companies.spec.ts` and
    // `interview-reports.spec.ts` open it with a real one.
    path: "/companies",
    visitors: ["user", "admin"],
    assert: heading("Companies", 1),
  },
  {
    path: "/reports",
    visitors: ["user", "admin"],
    assert: heading(/My Reports/, 1),
  },
  {
    // `generateStaticParams` emits one page per entry of `ReportDays`
    // (1, 14, 28 … 120), so `/reports/1` is a real statically exported route.
    path: "/reports/1",
    visitors: ["user", "admin"],
    assert: heading(/Report — Day 1 of/, 1),
  },
  {
    path: "/profile",
    visitors: ["user", "admin"],
    // The h1 is the user's display name (data-dependent); "Details" is the
    // first unconditional static heading on the page.
    assert: heading("Details"),
  },

  {
    // PRD 0012 (Plan corrections 23): the job board. Its data-driven
    // surfaces are `jobs.spec.ts`; this row proves the route boots.
    path: "/jobs",
    visitors: ["user", "admin"],
    assert: heading("Jobs", 1),
  },

  {
    // PRD 0007. The route is only USEFUL with `?id=<application>` — the picker
    // and the editor both need one — so the data-driven surfaces are covered by
    // `cv-builder.spec.ts` against a seeded application, not here. What this row
    // is worth is exactly what this suite is for: the route exists in the static
    // export, boots under its Suspense boundary and renders its own shell with
    // no uncaught error, which is what a `useSearchParams` page gets wrong first.
    path: "/applications/cv",
    visitors: ["user", "admin"],
    assert: heading("Application CV", 1),
  },

  // ---- admin -----------------------------------------------------------
  {
    path: "/admin",
    visitors: ["admin"],
    assert: heading("Admin Console", 1),
  },
  {
    path: "/admin/companies",
    visitors: ["admin"],
    assert: heading("Company Management", 1),
  },
  {
    path: "/admin/platforms",
    visitors: ["admin"],
    assert: heading("Platforms", 1),
  },
  {
    path: "/admin/users",
    visitors: ["admin"],
    assert: heading("User Management", 1),
  },
  {
    // ADR-0024: report webhooks assigned to a badge.
    path: "/admin/report-webhooks",
    visitors: ["admin"],
    assert: heading("Report webhooks", 1),
  },
  {
    // PRD 0012 (Plan corrections 23).
    path: "/admin/jobs",
    visitors: ["admin"],
    assert: heading("Job sources", 1),
  },
  {
    // PRD 0013: the beta features admin list.
    path: "/admin/features",
    visitors: ["admin"],
    assert: heading("Features", 1),
  },
  {
    // ADR-0024: the one-time choice of a new Borderless account. The seeded
    // users already answered it, so the page sends them on to the dashboard;
    // the choice itself is walked in `borderless-signin.spec.ts`.
    path: "/welcome",
    visitors: ["user"],
    assert: async (page) => {
      await page.waitForURL("**/dashboard");
      await expect(
        page.getByRole("heading", { name: "Dashboard", level: 1 }),
      ).toBeVisible();
    },
  },
  {
    // Insights is gone at every width (owner 2026-12-09: "move funnel
    // insigts to dashboard as a new panel and remove the page"): a saved
    // link lands on the dashboard, whose Funnel panel took its place.
    path: "/insights",
    visitors: ["user"],
    assert: async (page) => {
      await page.waitForURL("**/dashboard");
      await expect(
        page.getByRole("heading", { name: "Dashboard", level: 1 }),
      ).toBeVisible();
      await expect(page.getByRole("region", { name: "Funnel" })).toBeVisible();
    },
  },
  {
    // The phone's Account hub (ADR-0027). At desktop the address goes to the
    // profile (PRD 0021); the hub is walked in `shell-responsive.spec.ts`.
    path: "/account",
    visitors: ["user"],
    assert: async (page) => {
      await page.waitForURL("**/profile");
      await expect(
        page.getByRole("heading", { name: "Details" }),
      ).toBeVisible();
    },
  },
];

test.describe("every page renders against the real stack", () => {
  for (const pageCase of PAGES) {
    for (const visitor of pageCase.visitors) {
      test(`${pageCase.path} renders for ${visitor}`, async ({ page }) => {
        // Smoke-level guard: an uncaught exception means the page did not
        // really come up, even if some text happens to be on screen.
        const pageErrors: Error[] = [];
        page.on("pageerror", (error) => pageErrors.push(error));

        if (visitor !== "anon") {
          await loginAs(page, visitor);
        }

        await page.goto(pageCase.path);
        await pageCase.assert(page);

        expect(
          pageErrors.map((error) => error.message),
          `uncaught client-side error on ${pageCase.path}`,
        ).toEqual([]);
      });
    }
  }
});

test("/admin/supports redirects to /admin/platforms", async ({ page }) => {
  await loginAs(page, "admin");
  await page.goto("/admin/supports");
  await page.waitForURL("**/admin/platforms");
  await expect(
    page.getByRole("heading", { name: "Platforms", level: 1 }),
  ).toBeVisible();
});

test("/admin/discord-webhooks redirects to /admin/report-webhooks", async ({
  page,
}) => {
  await loginAs(page, "admin");
  await page.goto("/admin/discord-webhooks");
  await page.waitForURL("**/admin/report-webhooks");
  await expect(
    page.getByRole("heading", { name: "Report webhooks", level: 1 }),
  ).toBeVisible();
});

test("/cli forwards to /mcp, the page that replaced it", async ({ page }) => {
  await page.goto("/cli");
  await page.waitForURL("**/mcp");
  await expect(
    page.getByRole("heading", {
      name: "Applika in your AI assistant",
      level: 1,
    }),
  ).toBeVisible();
  // `replace`: Back does not land on `/cli` again.
  expect(new URL(page.url()).pathname).toBe("/mcp");
});

/**
 * ADR-0028: the CLI's own pages are deleted, with no message, forward or
 * placeholder. Their old links answer like any address no page owns, signed
 * out and signed in, and none of their words is left.
 */
for (const visitor of ["anon", "user"] as const) {
  test(`/device and /cli/code answer like any unknown page for ${visitor}`, async ({
    page,
  }) => {
    if (visitor !== "anon") await loginAs(page, visitor);
    for (const path of [
      "/device",
      "/device?code=BCDF-GHJK",
      "/cli/code",
      "/cli/code?code=e2e-code&state=e2e-state",
    ]) {
      await expectAnswersLikeAnUnknownPage(page, path);
      await expect(
        page.getByText(
          /Sign in a device|applika-cli|applika login|Paste this code/,
        ),
        path,
      ).toHaveCount(0);
    }
  });
}

test("the suite covers every page named in the acceptance criteria", () => {
  // Guards the table itself, because the suite is only as good as this list: a
  // route silently dropped from PAGES would leave the suite green while
  // covering less. The invariant is 25 routes, ALL of them exercised — the
  // `pending`/`pendingReason` parking mechanism is gone, so there is no longer
  // any way to keep a row in the table while skipping it at runtime.
  // 14 until PRD 0007 added `/cvs`; 17 since PRD 0009 added
  // `/admin/discord-webhooks`; 19 since PRD 0012 added `/jobs` and
  // `/admin/jobs` (Plan corrections 23); 20 since PRD 0013 added
  // `/admin/features`; 22 since PRD 0014 added `/device` and `/cli/code`;
  // 23 since Borderless sign-in added `/welcome` (`/admin/report-webhooks`
  // replaced `/admin/discord-webhooks`); 24 since the public `/cli` page
  // (`/mcp` since PRD 0023, which replaced it; `/cli` forwards there, tested
  // apart like the admin redirects); 26 since the phone shell added
  // `/insights` and `/account`; 24 since ADR-0028 deleted `/device` and
  // `/cli/code` (they answer like any unknown page, tested apart); 25 since
  // `/companies` opened to every user (ADR-0033).
  expect(PAGES).toHaveLength(25);

  // A row with no visitors generates no tests at all, which the length check
  // above cannot see. Same for a duplicated path: 15 rows covering 14 routes.
  // These two are the remaining ways to lose coverage without deleting a row.
  for (const pageCase of PAGES) {
    expect(
      pageCase.visitors.length,
      `${pageCase.path} has no visitors`,
    ).toBeGreaterThan(0);
  }
  expect(new Set(PAGES.map((pageCase) => pageCase.path)).size).toBe(
    PAGES.length,
  );
});
