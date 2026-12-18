import {
  expect,
  test,
  type APIRequestContext,
  type Locator,
  type Page,
  type Response,
} from "@playwright/test";

import {
  apiUrl,
  authCookieHeader,
  loginAs,
  type SeededRole,
} from "./support/auth";
import {
  PHONE,
  expectDocumentScrolls,
  expectNoSidewaysScroll,
  expectPhoneTargets,
} from "./support/phone";
import { answerHappened, reportSheet, skipReport } from "./support/reports";

/**
 * Managed interview types on the real stack (ADR-0029, PRD 0024 R-021,
 * R-026, R-037; mobile-design.md 7).
 *
 * `e2e-admin` creates an interview type on `/admin/interview-types`, once at
 * md and up (DeskAdminTypes' dialog) and once at 390×844 (AdminTypes'
 * sheet); both pages and the stage types tab pass the phone checks; then
 * `e2e-user` picks the new type in the timeline's Interview type select and
 * the event shows its name. Both tabs draw in dark (the default) and in
 * light, at md and up and at 390×844 (R-037). The types carry the run's
 * stamp in their names (so their keys never collide across runs) and are
 * deleted afterwards, once the user's applications (and so their events)
 * are gone.
 */

test.describe.configure({ mode: "serial" });

const STAMP = Date.now();
const DESK_NAME = `E2E pairing ${STAMP}`;
const DESK_KEY = `e2e_pairing_${STAMP}`;
const PHONE_NAME = `E2E whiteboard ${STAMP}`;
const PHONE_KEY = `e2e_whiteboard_${STAMP}`;

function headers(role: SeededRole) {
  return {
    Cookie: authCookieHeader(role),
    "Content-Type": "application/json",
  };
}

async function wipeApplications(request: APIRequestContext) {
  const response = await request.get(apiUrl("/applications"), {
    headers: headers("user"),
  });
  expect(response.ok(), await response.text()).toBeTruthy();
  for (const app of (await response.json()) as Array<{ id: string }>) {
    const deleted = await request.delete(apiUrl(`/applications/${app.id}`), {
      headers: headers("user"),
    });
    expect(deleted.ok(), await deleted.text()).toBeTruthy();
  }
}

async function removeTypes(request: APIRequestContext) {
  for (const key of [DESK_KEY, PHONE_KEY]) {
    const response = await request.delete(
      apiUrl(`/admin/interview-types/${key}`),
      { headers: headers("admin") },
    );
    expect([204, 404], await response.text()).toContain(response.status());
  }
}

async function createType(page: Page, name: string, phone: boolean) {
  await page
    .getByRole("button", {
      name: phone ? "+ New type" : "+ New interview type",
    })
    .click();
  const sheet = page.getByRole("dialog", { name: "New interview type" });
  await expect(sheet).toBeVisible();
  await sheet.getByLabel(/Name in English/).fill(name);
  await sheet.getByLabel(/Name in Português/).fill(`${name} pt`);
  await expect(sheet.getByLabel(/^Key/)).toHaveValue(
    name.toLowerCase().replace(/[^a-z0-9]+/g, "_"),
  );
  // A person taps the option's label; the radio inside it is visually hidden.
  await sheet
    .locator('[data-slot="stage-option"]', { hasText: /^Technical$/ })
    .click();
  await expect(sheet.getByRole("radio", { name: "Technical" })).toBeChecked();
  await sheet.getByRole("button", { name: "Create" }).click();
  await expect(sheet).toBeHidden({ timeout: 15_000 });
  await expect(
    page.locator('[data-slot="interview-types-notice"]'),
  ).toContainText(`${name} created.`);
}

const TAB_PATHS = [
  "/admin/interview-types",
  "/admin/interview-types/stages",
] as const;

/** The colours a theme paints the tab with: the heading's text, a surface. */
async function tabColours(page: Page, surface: string) {
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toBeVisible();
  const box = page.locator(surface).first();
  await expect(box).toBeVisible();
  return {
    text: await heading.evaluate((el) => getComputedStyle(el).color),
    surface: await box.evaluate((el) => getComputedStyle(el).backgroundColor),
  };
}

/** The surface each tab draws on: a table's card (md+) or a row's card. */
function surfaceOf(path: (typeof TAB_PATHS)[number], phone: boolean) {
  const stages = path.endsWith("/stages");
  if (phone) {
    return stages
      ? '[data-slot="stage-type-card"]'
      : '[data-slot="interview-type-card"]';
  }
  return stages
    ? 'div:has(> [data-slot="stage-types-table"])'
    : 'div:has(> [data-slot="interview-types-table"])';
}

test.beforeAll(async ({ request }) => {
  await wipeApplications(request);
  await removeTypes(request);
});

test.afterAll(async ({ request }) => {
  await wipeApplications(request);
  await removeTypes(request);
});

test("an admin creates an interview type at md and up", async ({ page }) => {
  await loginAs(page, "admin");
  await page.goto("/admin/interview-types");

  await expect(
    page.getByRole("heading", { level: 1, name: "Interview types" }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("navigation", { name: "Admin sections" })
      .getByRole("link", { name: "Interview types" }),
  ).toHaveAttribute("aria-current", "page");

  await createType(page, DESK_NAME, false);

  const row = page.locator(
    `tr[data-slot="interview-type-row"][data-key="${DESK_KEY}"]`,
  );
  await expect(row).toBeVisible();
  await expect(row.getByText("New")).toBeVisible();
  await expect(
    row.getByRole("combobox", { name: `Report stage for ${DESK_NAME}` }),
  ).toHaveValue("technical");
});

test.describe("at 390×844", () => {
  test.use({ viewport: PHONE });

  test("an admin creates an interview type below md", async ({ page }) => {
    await loginAs(page, "admin");
    await page.goto("/admin/interview-types");

    await expect(
      page.getByRole("heading", { level: 1, name: "Interview types" }),
    ).toBeVisible();
    await expect(
      page.locator('[data-slot="phone-admin-interview-types"]'),
    ).toBeVisible();
    await expect(page.getByText(DESK_NAME, { exact: true })).toBeVisible();
    await expectPhoneTargets(page, 10, ['[data-slot="admin-phone-chips"]']);
    await expectNoSidewaysScroll(page);
    await expectDocumentScrolls(page);

    await createType(page, PHONE_NAME, true);
    await expect(page.getByText(PHONE_NAME, { exact: true })).toBeVisible();
    await expectNoSidewaysScroll(page);
  });

  test("the report stage types tab passes the phone checks", async ({
    page,
  }) => {
    await loginAs(page, "admin");
    await page.goto("/admin/interview-types/stages");

    await expect(
      page
        .getByRole("navigation", { name: "Interview setup" })
        .getByRole("link", { name: "Stage types" }),
    ).toHaveAttribute("aria-current", "page");
    await expect(page.getByText("Other", { exact: true })).toBeVisible();
    await expectPhoneTargets(page, 10, ['[data-slot="admin-phone-chips"]']);
    await expectNoSidewaysScroll(page);
  });

  test("both tabs draw in dark and in light below md", async ({ page }) => {
    await loginAs(page, "admin");
    const html = page.locator("html");
    const dark: Record<string, { text: string; surface: string }> = {};
    for (const path of TAB_PATHS) {
      await page.goto(path);
      await expect(html, path).toHaveClass(/\bdark\b/);
      dark[path] = await tabColours(page, surfaceOf(path, true));
    }

    // The phone's theme switch lives in the Account hub.
    await page.goto("/account");
    const theme = page.getByRole("radiogroup", { name: "Theme" });
    await theme.getByRole("radio", { name: "Light", exact: true }).click();
    await expect(html).not.toHaveClass(/\bdark\b/);
    try {
      for (const path of TAB_PATHS) {
        await page.goto(path);
        await expect(html, path).not.toHaveClass(/\bdark\b/);
        const light = await tabColours(page, surfaceOf(path, true));
        expect(light.text, path).not.toBe(dark[path].text);
        expect(light.surface, path).not.toBe(dark[path].surface);
        await expectNoSidewaysScroll(page);
      }
    } finally {
      await page.goto("/account");
      await theme.getByRole("radio", { name: "Dark", exact: true }).click();
      await expect(html).toHaveClass(/\bdark\b/);
    }
  });
});

test("both tabs draw in dark and in light at md and up", async ({ page }) => {
  await loginAs(page, "admin");
  const html = page.locator("html");
  const toggle = page
    .locator("header")
    .first()
    .getByRole("button", { name: "Toggle theme", exact: true });
  for (const path of TAB_PATHS) {
    await page.goto(path);
    const link = path.endsWith("/stages")
      ? "Report stage types"
      : "Interview types";
    await expect(
      page
        .getByRole("navigation", { name: "Interview setup" })
        .getByRole("link", { name: link, exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await expect(html, path).toHaveClass(/\bdark\b/);
    const dark = await tabColours(page, surfaceOf(path, false));

    await toggle.click();
    await expect(html, path).not.toHaveClass(/\bdark\b/);
    const light = await tabColours(page, surfaceOf(path, false));
    expect(light.text, path).not.toBe(dark.text);
    expect(light.surface, path).not.toBe(dark.surface);

    await toggle.click();
    await expect(html, path).toHaveClass(/\bdark\b/);
  }
});

test("a user picks the admin's new type in the picker", async ({
  page,
  request,
}) => {
  const supports = await request.get(apiUrl("/supports"), {
    headers: headers("user"),
  });
  const platformId = (
    (await supports.json()) as {
      platforms: Array<{ id: string }>;
    }
  ).platforms[0].id;
  const role = `Managed types engineer ${STAMP}`;
  const created = await request.post(apiUrl("/applications"), {
    headers: headers("user"),
    data: {
      company: { name: `Managed Types Co ${STAMP}`, url: null },
      platform_id: platformId,
      role,
      mode: "active",
      application_date: new Date(Date.now() - 86_400_000)
        .toISOString()
        .slice(0, 10),
    },
  });
  expect(created.ok(), await created.text()).toBeTruthy();

  await loginAs(page, "user");
  await page.goto("/applications");
  await page.getByText(role, { exact: true }).click();
  await page
    .getByRole("button", { name: /add event/i })
    .first()
    .click();
  const dialog = page.getByRole("dialog", { name: "Add event" });
  await expect(dialog).toBeVisible();

  await dialog.getByRole("combobox", { name: "Interview type" }).click();
  await page.getByRole("option", { name: DESK_NAME, exact: true }).click();
  await answerHappened(dialog, false);
  await dialog.getByRole("button", { name: /add event/i }).click();
  await expect(dialog).toBeHidden({ timeout: 15_000 });

  await expect(
    page.getByText(new RegExp(`interview type:\\s*${DESK_NAME}`, "i")),
  ).toBeVisible({ timeout: 15_000 });
});

// ---------------------------------------------------------------------------
// Stage reports (ADR-0029, PRD 0024 R-001..R-008, R-013, R-037): every
// user has them (ADR-0033).
// ---------------------------------------------------------------------------

async function newApplication(
  request: APIRequestContext,
  role: string,
  company: string,
): Promise<string> {
  const supports = await request.get(apiUrl("/supports"), {
    headers: headers("user"),
  });
  const platformId = (
    (await supports.json()) as { platforms: Array<{ id: string }> }
  ).platforms[0].id;
  const created = await request.post(apiUrl("/applications"), {
    headers: headers("user"),
    data: {
      company: { name: company, url: null },
      platform_id: platformId,
      role,
      mode: "active",
      application_date: new Date(Date.now() - 7 * 86_400_000)
        .toISOString()
        .slice(0, 10),
    },
  });
  expect(created.ok(), await created.text()).toBeTruthy();
  return ((await created.json()) as { id: string }).id;
}

async function addInterview(
  request: APIRequestContext,
  applicationId: string,
  occurred: boolean,
) {
  const added = await request.post(
    apiUrl(`/applications/${applicationId}/timeline`),
    {
      headers: headers("user"),
      data: {
        event_type: "interview",
        interview_type: "technical",
        event_date: new Date(Date.now() - 2 * 86_400_000)
          .toISOString()
          .slice(0, 10),
        occurred,
      },
    },
  );
  expect(added.ok(), await added.text()).toBeTruthy();
}

async function statuses(request: APIRequestContext, applicationId: string) {
  const listed = await request.get(
    apiUrl(`/applications/${applicationId}/timeline`),
    { headers: headers("user") },
  );
  expect(listed.ok(), await listed.text()).toBeTruthy();
  return ((await listed.json()) as Array<{ report_status: string | null }>).map(
    (event) => event.report_status,
  );
}

test("a stage logged Not yet is asked on the next update, skipped, then reported later", async ({
  page,
  request,
}) => {
  const role = `Reports engineer ${STAMP}`;
  const company = `Reports Co ${STAMP}`;
  const appId = await newApplication(request, role, company);

  await loginAs(page, "user");
  await page.goto("/applications");
  await page.getByText(role, { exact: true }).click();
  await page
    .getByRole("button", { name: /add event/i })
    .first()
    .click();
  let form = page.getByRole("dialog", { name: "Add event" });
  await expect(form).toContainText("First update · nothing to report yet");
  await form.getByRole("combobox", { name: "Interview type" }).click();
  await page.getByRole("option", { name: "Technical", exact: true }).click();
  // R-001: no default, and the event does not save without an answer.
  await form.getByRole("button", { name: /add event/i }).click();
  await expect(form.getByText("Tell us if it has happened.")).toBeVisible();
  await answerHappened(form, false);
  await form.getByRole("button", { name: /add event/i }).click();
  await expect(form).toBeHidden({ timeout: 15_000 });
  await expect(page.getByText("Scheduled", { exact: true })).toBeVisible();

  // R-003: the next update asks that stage first; it looks required.
  await page
    .getByRole("button", { name: /add event/i })
    .first()
    .click();
  const sheet = reportSheet(page);
  await expect(sheet).toContainText("Step 1 of 3 · Before your update");
  await expect(sheet).toContainText("How was the technical interview?");
  await expect(
    sheet.getByRole("button", { name: "Share report" }),
  ).toHaveAttribute("aria-disabled", "true");
  await expect(sheet.getByRole("status")).toContainText("or tick Skip.");
  await skipReport(page);

  // Then the event: a denial, its own report next (R-004), dismissed.
  form = page.getByRole("dialog", { name: "Add event" });
  await expect(form).toContainText("Step 2 of 3 · New update");
  const happened = form.getByRole("group", { name: /^Has it happened\?/ });
  await expect(happened).toBeVisible();
  // Offers and denials have always happened: never asked (R-004).
  await form.getByRole("radio", { name: "Offer", exact: true }).click();
  await expect(happened).toHaveCount(0);
  await form.getByRole("radio", { name: "Denied", exact: true }).click();
  await expect(happened).toHaveCount(0);
  await form.getByRole("checkbox", { name: "Close the application" }).uncheck();
  await form.getByRole("button", { name: /add event/i }).click();
  await expect(form).toBeHidden({ timeout: 15_000 });
  await expect(reportSheet(page)).toContainText("How did the process end?");
  await page.keyboard.press("Escape");
  await expect(reportSheet(page)).toBeHidden();
  expect(await statuses(request, appId)).toEqual(["skipped", "pending"]);

  // R-013: report both later from the timeline.
  await page.getByRole("button", { name: "Report it after all" }).click();
  let later = reportSheet(page);
  await expect(later).toContainText("Your report");
  await later.getByRole("button", { name: "System design" }).click();
  await later.getByRole("button", { name: "4, Hard" }).click();
  await later
    .getByRole("textbox", { name: /next candidate/i })
    .fill("They care about trade-offs.");
  await later.getByRole("button", { name: "Share report" }).click();
  await expect(later).toBeHidden({ timeout: 15_000 });

  await page.getByRole("button", { name: "Add report" }).click();
  later = reportSheet(page);
  await later.getByRole("button", { name: "Email", exact: true }).click();
  await later.getByRole("button", { name: "Generic" }).click();
  await later.getByRole("button", { name: "2, Easy" }).click();
  await later
    .getByRole("textbox", { name: /next candidate/i })
    .fill("A form email.");
  await later.getByRole("button", { name: "Share report" }).click();
  await expect(later).toBeHidden({ timeout: 15_000 });
  await expect(page.getByText("Reported", { exact: true })).toHaveCount(2);
  expect(await statuses(request, appId)).toEqual(["reported", "reported"]);
});

test("closing with an unreported stage asks for its report before the close form", async ({
  page,
  request,
}) => {
  const role = `Close reports engineer ${STAMP}`;
  const company = `Close Reports Co ${STAMP}`;
  const appId = await newApplication(request, role, company);
  await addInterview(request, appId, true);

  await loginAs(page, "user");
  await page.goto("/applications");
  await page.getByText(role, { exact: true }).click();
  await page
    .getByRole("button", { name: `Close ${role} at ${company}`, exact: true })
    .click();
  const sheet = reportSheet(page);
  await expect(sheet).toContainText("Step 1 of 2 · Before you close");
  await expect(sheet).toContainText("still without a report");
  await skipReport(page);
  const close = page.getByRole("dialog", { name: "Close application" });
  await expect(close).toContainText("Step 2 of 2 · Close");
  await close.getByRole("button", { name: "Close application" }).click();
  await expect(close).toBeHidden({ timeout: 15_000 });
  expect(await statuses(request, appId)).toEqual(["skipped"]);
});

/** The colours a theme paints a report status pill and a report sheet with. */
async function reportColours(page: Page, open: () => Promise<void>) {
  const pill = page
    .locator('[data-slot="report-status"][data-status="not_yet"]')
    .first();
  await expect(pill).toBeVisible();
  const paint = (el: Element) => {
    const style = getComputedStyle(el);
    return { text: style.color, surface: style.backgroundColor };
  };
  const pillColours = await pill.evaluate(paint);
  await open();
  const sheet = reportSheet(page);
  await expect(sheet).toBeVisible({ timeout: 15_000 });
  const sheetColours = {
    surface: (await sheet.evaluate(paint)).surface,
    text: (await sheet.getByRole("heading").first().evaluate(paint)).text,
  };
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  return { pill: pillColours, sheet: sheetColours };
}

function expectRepainted(
  light: Awaited<ReturnType<typeof reportColours>>,
  dark: Awaited<ReturnType<typeof reportColours>>,
) {
  for (const part of ["pill", "sheet"] as const) {
    expect(light[part].text, part).not.toBe(dark[part].text);
    expect(light[part].surface, part).not.toBe(dark[part].surface);
  }
}

test("a report sheet and a status pill draw in dark and in light at md and up", async ({
  page,
  request,
}) => {
  const role = `Theme reports engineer ${STAMP}`;
  const company = `Theme Reports Co ${STAMP}`;
  const appId = await newApplication(request, role, company);
  await addInterview(request, appId, false);

  await loginAs(page, "user");
  await page.goto("/applications");
  await page.getByText(role, { exact: true }).click();
  const html = page.locator("html");
  const toggle = page
    .locator("header")
    .first()
    .getByRole("button", { name: "Toggle theme", exact: true });
  // Log update asks the stage logged Not yet first; Esc cancels it.
  const open = () =>
    page
      .getByRole("button", { name: /add event/i })
      .first()
      .click();

  await expect(html).toHaveClass(/\bdark\b/);
  const dark = await reportColours(page, open);
  await toggle.click();
  await expect(html).not.toHaveClass(/\bdark\b/);
  try {
    expectRepainted(await reportColours(page, open), dark);
  } finally {
    await toggle.click();
    await expect(html).toHaveClass(/\bdark\b/);
  }
  expect(await statuses(request, appId)).toEqual(["not_yet"]);
});

test.describe("stage reports below md", () => {
  test.use({ viewport: PHONE });

  test("Log update asks the due stage in a bottom sheet, then the event", async ({
    page,
    request,
  }) => {
    const role = `Phone reports engineer ${STAMP}`;
    const company = `Phone Reports Co ${STAMP}`;
    const appId = await newApplication(request, role, company);
    await addInterview(request, appId, false);

    await loginAs(page, "user");
    await page.goto(`/applications?focus=${appId}`);
    await expect(page.getByText("Scheduled", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Log update" }).click();
    const sheet = reportSheet(page);
    await expect(sheet).toHaveAttribute("data-slot", "phone-sheet");
    await expect(sheet).toContainText("How was the technical interview?");
    await expectNoSidewaysScroll(page);
    await skipReport(page);

    const form = page.getByRole("dialog", { name: "Add event" });
    await expect(form).toBeVisible();
    await answerHappened(form, false);
    await form.getByRole("button", { name: /add event/i }).click();
    await expect(form).toBeHidden({ timeout: 15_000 });
    await expect(page.getByText("Skipped", { exact: true })).toBeVisible();
    await expect(page.getByText("Scheduled", { exact: true })).toBeVisible();
    await expectDocumentScrolls(page);
    expect(await statuses(request, appId)).toEqual(["skipped", "not_yet"]);
  });

  test("a report sheet and a status pill draw in dark and in light below md", async ({
    page,
    request,
  }) => {
    const role = `Phone theme reports engineer ${STAMP}`;
    const company = `Phone Theme Reports Co ${STAMP}`;
    const appId = await newApplication(request, role, company);
    await addInterview(request, appId, false);

    await loginAs(page, "user");
    const html = page.locator("html");
    const open = () => page.getByRole("button", { name: "Log update" }).click();
    await page.goto(`/applications?focus=${appId}`);
    await expect(html).toHaveClass(/\bdark\b/);
    const dark = await reportColours(page, open);

    // The phone's theme switch lives in the Account hub.
    await page.goto("/account");
    const theme = page.getByRole("radiogroup", { name: "Theme" });
    await theme.getByRole("radio", { name: "Light", exact: true }).click();
    await expect(html).not.toHaveClass(/\bdark\b/);
    try {
      await page.goto(`/applications?focus=${appId}`);
      await expect(html).not.toHaveClass(/\bdark\b/);
      expectRepainted(await reportColours(page, open), dark);
    } finally {
      await page.goto("/account");
      await theme.getByRole("radio", { name: "Dark", exact: true }).click();
      await expect(html).toHaveClass(/\bdark\b/);
    }
    expect(await statuses(request, appId)).toEqual(["not_yet"]);
  });
});

// ---------------------------------------------------------------------------
// The company page, its report floor, flags and the admin's Flagged reports
// (ADR-0029, PRD 0024 R-014..R-020, R-031..R-037). Every user has the
// reports and the company page (ADR-0033); e2e-user has platform_insights
// too, e2e-discord does not.
// ---------------------------------------------------------------------------

test.describe("the company page, flags and platform insights", () => {
  const COMPANY = `E2E Reports Inc ${STAMP}`;
  const NOTES: Record<"user" | "admin" | "discord", string> = {
    user: `Two interviewers, 90 minutes ${STAMP}.`,
    admin: `A take-home with a short call ${STAMP}.`,
    discord: `They asked about my salary range ${STAMP}.`,
  };
  const created: Array<{ role: SeededRole; id: string }> = [];
  let companyId = "";
  // Three days ago: the only date a report shows is its month.
  const DAY = new Date(Date.now() - 3 * 86_400_000);
  const MONTH = new Intl.DateTimeFormat("en", {
    month: "short",
    year: "numeric",
  }).format(new Date(DAY.getFullYear(), DAY.getMonth(), 1));
  const ISO_DAY = `${DAY.getFullYear()}-${String(DAY.getMonth() + 1).padStart(2, "0")}-${String(DAY.getDate()).padStart(2, "0")}`;

  async function report(request: APIRequestContext, role: SeededRole) {
    const supports = await request.get(apiUrl("/supports"), {
      headers: headers(role),
    });
    const platformId = (
      (await supports.json()) as { platforms: Array<{ id: string }> }
    ).platforms[0].id;
    const app = await request.post(apiUrl("/applications"), {
      headers: headers(role),
      data: {
        company: companyId,
        platform_id: platformId,
        role: `Secret role of ${role} ${STAMP}`,
        mode: "active",
        application_date: new Date(Date.now() - 10 * 86_400_000)
          .toISOString()
          .slice(0, 10),
      },
    });
    expect(app.ok(), await app.text()).toBeTruthy();
    const appId = ((await app.json()) as { id: string }).id;
    created.push({ role, id: appId });
    const event = await request.post(
      apiUrl(`/applications/${appId}/timeline`),
      {
        headers: headers(role),
        data: {
          event_type: "interview",
          interview_type: "technical",
          event_date: ISO_DAY,
          occurred: true,
        },
      },
    );
    expect(event.ok(), await event.text()).toBeTruthy();
    const eventId = ((await event.json()) as { id: string }).id;
    const shared = await request.put(
      apiUrl(`/applications/${appId}/timeline/${eventId}/report`),
      {
        headers: headers(role),
        data: {
          topics: ["System design"],
          difficulty: 3,
          notes: NOTES[role as keyof typeof NOTES],
        },
      },
    );
    expect(shared.ok(), await shared.text()).toBeTruthy();
    return appId;
  }

  /** The next read of the user's features, as the page asks for it. */
  function featuresRead(page: Page) {
    return page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith("/users/me/features") &&
        response.request().method() === "GET",
    );
  }

  /** The features read leaves out platform insights. */
  async function expectNoInsights(read: Response) {
    const body = (await read.json()) as { features: Array<{ key: string }> };
    const keys = body.features.map((feature) => feature.key);
    expect(keys).not.toContain("platform_insights");
  }

  test.beforeAll(async ({ request }) => {
    const company = await request.post(apiUrl("/admin/companies"), {
      headers: headers("admin"),
      data: { name: COMPANY, url: `https://reports-${STAMP}.example` },
    });
    expect(company.ok(), await company.text()).toBeTruthy();
    companyId = ((await company.json()) as { id: string }).id;
  });

  test.afterAll(async ({ request }) => {
    for (const { role, id } of created) {
      await request.delete(apiUrl(`/applications/${id}`), {
        headers: headers(role),
      });
    }
    if (companyId) {
      await request.delete(apiUrl(`/admin/companies/${companyId}`), {
        headers: headers("admin"),
      });
    }
  });

  test("Not enough reports yet until three users report, then the reports with their month only, and a flag hides one for its flagger", async ({
    page,
    request,
  }) => {
    await report(request, "user");
    await loginAs(page, "user");
    await page.goto(`/companies/view?id=${companyId}`);
    await expect(
      page.getByRole("heading", { level: 1, name: COMPANY }),
    ).toBeVisible();
    const section = page.getByRole("region", { name: "Interview reports" });
    await expect(section.getByText("Not enough reports yet")).toBeVisible();
    await expect(section).not.toContainText("from candidates");
    await expect(page.locator('[data-slot="company-report"]')).toHaveCount(0);

    // The application's company row says the same, never a count (R-014).
    await page.goto("/applications");
    await page
      .getByText(`Secret role of user ${STAMP}`, { exact: true })
      .click();
    const row = page.locator('[data-slot="company-reports-link"]');
    await expect(row).toContainText("Not enough reports yet");
    await expect(row).toContainText(`${COMPANY} page`);

    // A second user reports: two authors are still below the floor, the
    // authors included (PRD 0024 edge case). Read afresh, not the page the
    // first author's read left in the cache: a reload, and the API's own
    // answer checked.
    await report(request, "admin");
    await row.click();
    await page.waitForURL(/\/companies\/view\?/);
    const twoAuthors = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith(
          `/companies/${companyId}/profile`,
        ) && response.request().method() === "GET",
    );
    await page.reload();
    const below = (await (await twoAuthors).json()) as {
      enough_reports: boolean;
      report_count?: number;
    };
    expect(below.enough_reports).toBe(false);
    expect(below).not.toHaveProperty("report_count");
    await expect(section.getByText("Not enough reports yet")).toBeVisible();
    await expect(section).not.toContainText("from candidates");
    const cards = page.locator('[data-slot="company-report"]');
    await expect(cards).toHaveCount(0);
    // The company's numbers hold the same floor: two users applied here, so
    // the metrics block says so and names no role (ADR-0032).
    const metrics = page.locator('[data-slot="company-metrics"]');
    await expect(metrics).toHaveAttribute("data-enough", "false");
    await expect(page.locator('[data-slot="company-roles"]')).toHaveCount(0);
    // The one role on the page is the user's own application, opened from
    // its row: never another user's.
    await expect(page.locator("main").getByText(/Secret role/)).toHaveCount(1);
    await expect(
      page.locator('[data-slot="company-your-application"]'),
    ).toContainText(`Secret role of user ${STAMP}`);

    // A third: every visible report shows at once (R-016).
    await report(request, "discord");
    await page.reload();
    await expect(section).toContainText("3 reports from candidates");
    await expect(cards).toHaveCount(3);
    for (const card of await cards.all()) {
      // The month, and nothing finer: never the day.
      await expect(card.locator('[data-slot="report-month"]')).toHaveText(
        MONTH,
      );
    }
    for (const role of ["user", "admin", "discord"] as const) {
      await expect(section).toContainText(NOTES[role]);
    }
    // Never the author, the role or the exact date. The role check is on
    // the reports: the metrics block above them names the most applied
    // roles on purpose (ADR-0032), never as part of a report.
    await expect(section).not.toContainText("Secret role");
    for (const card of await cards.all()) {
      await expect(card).not.toContainText("Secret role");
    }
    await expect(page.locator("main")).not.toContainText(ISO_DAY);
    await expect(page.locator("main")).not.toContainText("e2e-");
    await expect(
      section.getByRole("img", {
        name: /^Technical: 3(\.0)? of 5 from 3 reports$/,
      }),
    ).toBeVisible();

    // Three users applied here: the numbers show, with the most applied
    // roles, one application each, and no user behind them.
    await expect(metrics).toHaveAttribute("data-enough", "true");
    const roles = page.locator('[data-slot="company-roles"]');
    await expect(roles).toBeVisible();
    for (const role of ["user", "admin", "discord"] as const) {
      await expect(roles).toContainText(
        new RegExp(`Secret role of ${role}`, "i"),
      );
    }
    await expect(roles).not.toContainText("e2e-");

    // A user flags one: it leaves their list at once; the count keeps it.
    const target = cards.filter({ hasText: NOTES.discord });
    await target.getByRole("button", { name: "Flag" }).click();
    const dialog = page.getByRole("dialog", { name: "Flag this report" });
    await expect(
      dialog.getByRole("button", { name: "Send flag" }),
    ).toHaveAttribute("aria-disabled", "true");
    await dialog.getByText("False or spam", { exact: true }).click();
    await dialog.getByRole("textbox", { name: /Details/ }).fill("Made up.");
    await dialog.getByRole("button", { name: "Send flag" }).click();
    await expect(dialog).toBeHidden({ timeout: 15_000 });
    await expect(page.getByText("Thanks — we'll review it")).toBeVisible();
    await expect(cards).toHaveCount(2);
    await expect(section).not.toContainText(NOTES.discord);
    // Its card and Flag are gone: focus waits on the section's heading.
    await expect(
      section.getByRole("heading", { level: 2, name: "Interview reports" }),
    ).toBeFocused();
    // Read again from the API: the flagger still does not see it, and the
    // count keeps it (one flag never hides a report for everyone).
    await page.reload();
    await expect(cards).toHaveCount(2);
    await expect(section).not.toContainText(NOTES.discord);
    await expect(section).toContainText("3 reports from candidates");

    // The company row now says the count.
    await page.goto("/applications");
    await page
      .getByText(`Secret role of user ${STAMP}`, { exact: true })
      .click();
    await expect(row).toContainText("3 interview reports");
  });

  test("an admin reviews the flagged report and restores it", async ({
    page,
  }) => {
    await loginAs(page, "admin");
    await page.goto("/admin/flagged-reports");
    await expect(
      page.getByRole("heading", { level: 1, name: "Flagged reports" }),
    ).toBeVisible();
    const card = page
      .locator('[data-slot="flagged-report"]')
      .filter({ hasText: NOTES.discord });
    await expect(card).toContainText(COMPANY);
    await expect(card).toContainText("Open");
    await expect(card).toContainText("False or spam");
    await expect(card).toContainText("Made up.");
    await expect(card).not.toContainText("e2e-");
    await card.getByRole("button", { name: "Restore" }).click();
    await expect(
      page.getByText("Report restored: it shows on the company page again."),
    ).toBeVisible();
    await page
      .getByRole("group", { name: "Show" })
      .getByRole("button", { name: "All" })
      .click();
    await expect(card).toContainText("Restored");
    await expect(card.getByRole("button", { name: "Restore" })).toHaveCount(0);
  });

  test("a user on no beta list opens the company page and its row, but not the platform insights", async ({
    page,
    request,
  }) => {
    // e2e-discord reported above; the seed leaves it off platform_insights.
    // The reports and the company page are every user's (ADR-0033).
    await loginAs(page, "discord");
    await page.goto(`/companies/view?id=${companyId}`);
    await expect(
      page.getByRole("heading", { level: 1, name: COMPANY }),
    ).toBeVisible();
    await page.goto("/insights/platforms");
    await expect(page.getByText("Oops! Page not found")).toBeVisible();

    // The absence check waits for the user's features to be read.
    let features = featuresRead(page);
    await page.goto("/dashboard");
    await expectNoInsights(await features);
    await expect(
      page.getByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeVisible();
    await expect(page.getByRole("region", { name: "Funnel" })).toBeVisible();
    await expect(page.locator('[data-slot="platforms-card"]')).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Companies" })).toBeVisible();
    features = featuresRead(page);
    await page.goto("/applications");
    await expectNoInsights(await features);
    await page
      .getByText(`Secret role of discord ${STAMP}`, { exact: true })
      .click();
    await expect(
      page.locator('[data-slot="company-reports-link"]'),
    ).toHaveCount(1);
    // The API is the rule: the company is open, the insights unknown.
    const profile = await request.get(
      apiUrl(`/companies/${companyId}/profile`),
      { headers: headers("discord") },
    );
    expect(profile.status()).toBe(200);
    const insights = await request.get(apiUrl("/insights/platforms"), {
      headers: headers("discord"),
    });
    expect(insights.status()).toBe(404);
  });

  test("the new screens and the flag sheet draw in dark and in light at md and up", async ({
    page,
  }) => {
    const html = page.locator("html");
    const toggle = page
      .locator("header")
      .first()
      .getByRole("button", { name: "Toggle theme", exact: true });
    for (const screen of themedScreens(false)) {
      await loginAs(page, screen.role);
      await page.goto(screen.path);
      await expect(html, screen.path).toHaveClass(/\bdark\b/);
      const dark = await screen.paint(page);
      await toggle.click();
      await expect(html, screen.path).not.toHaveClass(/\bdark\b/);
      try {
        expectNewPaint(await screen.paint(page), dark, screen.path);
      } finally {
        await toggle.click();
        await expect(html, screen.path).toHaveClass(/\bdark\b/);
      }
    }
  });

  test("the dashboard carries the Funnel and the Job platforms card, and Platforms lists every platform", async ({
    page,
    request,
  }) => {
    // The owner, 2026-12-09: "move funnel insigts to dashboard as a new
    // panel and remove the page".
    await loginAs(page, "user");
    await page.goto("/insights");
    await page.waitForURL("**/dashboard");
    await expect(
      page.getByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeVisible();
    await expect(page.getByText("Conversion Rate")).toBeVisible();
    const funnel = page.getByRole("region", { name: "Funnel" });
    await expect(funnel.locator("[data-stage]")).toHaveCount(4);
    const card = page.getByRole("region", { name: "Job platforms" });
    await expect(card).toBeVisible();
    await expect(
      page.getByRole("navigation", { name: "Primary" }).getByRole("link", {
        name: "Insights",
      }),
    ).toHaveCount(0);

    await card.getByRole("link", { name: /^See all/ }).click();
    await page.waitForURL("**/insights/platforms");
    await expect(
      page.getByRole("heading", { level: 1, name: "Job platforms" }),
    ).toBeVisible();
    // The crumb returns to the dashboard, where the card is.
    await expect(
      page
        .locator('[data-slot="insights-platforms-desktop"]')
        .getByRole("link", { name: "Dashboard" }),
    ).toHaveAttribute("href", "/dashboard");
    const table = page.getByRole("table");
    await expect(table.locator("[data-platform]").first()).toBeVisible();
    // Every platform the user can see, used or not: the public ones and
    // their own.
    const supports = await request.get(apiUrl("/supports"), {
      headers: headers("user"),
    });
    expect(supports.ok(), await supports.text()).toBeTruthy();
    const visible = ((await supports.json()) as { platforms: unknown[] })
      .platforms.length;
    expect(visible).toBeGreaterThan(3);
    await expect(table.locator("[data-platform]")).toHaveCount(visible);
    // Most platforms have no application from 3 users on the e2e stack.
    await expect(table).toContainText("Not enough data yet");
    await expect(
      page.getByText(/A reply is any interview, offer or denial/),
    ).toBeVisible();
  });

  test.describe("below md", () => {
    test.use({ viewport: PHONE });

    test("the company page, Today's Job platforms card, Platforms and Flagged reports keep phone targets and scroll the document", async ({
      page,
    }) => {
      await loginAs(page, "user");
      await page.goto(`/companies/view?id=${companyId}`);
      await expect(
        page.getByRole("heading", { level: 1, name: COMPANY }),
      ).toBeVisible();
      await expect(page.locator('[data-slot="phone-company"]')).toBeVisible();
      // Opened directly, not from an application: back to the company search.
      await expect(
        page.getByRole("banner").getByRole("link", { name: "Companies" }),
      ).toBeVisible();
      // It opens on Overview; the reports are a tab away.
      const tabs = page.getByRole("tablist", { name: "Company sections" });
      await expect(tabs.getByRole("tab", { name: "Overview" })).toHaveAttribute(
        "aria-selected",
        "true",
      );
      await expectPhoneTargets(page, 3);
      await expectNoSidewaysScroll(page);
      await tabs.getByRole("tab", { name: /^Reports/ }).click();
      await expect(page.locator('[data-slot="company-report"]')).toHaveCount(2);
      await expectPhoneTargets(page, 6);
      await expectNoSidewaysScroll(page);
      await expectDocumentScrolls(page);

      // The ⋯ opens the flag sheet as a bottom sheet.
      await page
        .locator('[data-slot="company-report"]')
        .first()
        .getByRole("button", { name: "Report options" })
        .click();
      const sheet = page.getByRole("dialog", { name: "Flag this report" });
      await expect(sheet).toHaveAttribute("data-slot", "phone-sheet");
      // The five reasons are labels around hidden radios, which the
      // page-wide check does not measure: each is measured here, with
      // Cancel and Send flag, in the sheet, 44px each way.
      const sheetTargets = sheet.locator(
        "label[data-reason], button[data-action]",
      );
      await expect(sheetTargets).toHaveCount(7);
      for (const target of await sheetTargets.all()) {
        const box = await target.boundingBox();
        const name = (await target.textContent())?.trim();
        expect(box, name).not.toBeNull();
        expect(box!.height, name).toBeGreaterThanOrEqual(44);
        expect(box!.width, name).toBeGreaterThanOrEqual(44);
      }
      // And no control on the page is under 44px while the sheet is open.
      await expectPhoneTargets(page, 2);
      await expectNoSidewaysScroll(page);
      await sheet.getByRole("button", { name: "Cancel" }).click();
      await expect(sheet).toBeHidden();

      await page.goto("/dashboard");
      await expect(
        page.getByRole("region", { name: "Job platforms" }),
      ).toBeVisible();
      await expectPhoneTargets(page, 6);
      await expectNoSidewaysScroll(page);

      await page.goto("/insights/platforms");
      await expect(
        page.getByRole("heading", { level: 1, name: "Job platforms" }),
      ).toBeVisible();
      await expect(
        page.getByRole("radio", { name: "Most used by you" }),
      ).toBeVisible();
      await expect(
        page.getByRole("banner").getByRole("link", { name: "Today" }),
      ).toHaveAttribute("href", "/dashboard");
      await expectPhoneTargets(page, 3);
      await expectNoSidewaysScroll(page);
      await expectDocumentScrolls(page);

      await loginAs(page, "admin");
      await page.goto("/admin/flagged-reports");
      await expect(
        page.getByRole("heading", { level: 1, name: "Flagged reports" }),
      ).toBeVisible();
      await page.getByRole("radio", { name: "All" }).click();
      await expect(
        page
          .locator('[data-slot="flagged-report"]')
          .filter({ hasText: NOTES.discord }),
      ).toContainText("Restored");
      await expectPhoneTargets(page, 6);
      await expectNoSidewaysScroll(page);
      await expectDocumentScrolls(page);
    });

    test("the new screens and the flag sheet draw in dark and in light below md", async ({
      page,
    }) => {
      const html = page.locator("html");
      const screens = themedScreens(true);
      const dark: Paint[][] = [];
      for (const screen of screens) {
        await loginAs(page, screen.role);
        await page.goto(screen.path);
        await expect(html, screen.path).toHaveClass(/\bdark\b/);
        dark.push(await screen.paint(page));
      }

      // The phone's theme switch lives in the Account hub.
      await page.goto("/account");
      const theme = page.getByRole("radiogroup", { name: "Theme" });
      await theme.getByRole("radio", { name: "Light", exact: true }).click();
      await expect(html).not.toHaveClass(/\bdark\b/);
      try {
        for (const [index, screen] of screens.entries()) {
          await loginAs(page, screen.role);
          await page.goto(screen.path);
          await expect(html, screen.path).not.toHaveClass(/\bdark\b/);
          expectNewPaint(await screen.paint(page), dark[index], screen.path);
          await expectNoSidewaysScroll(page);
        }
      } finally {
        await page.goto("/account");
        await theme.getByRole("radio", { name: "Dark", exact: true }).click();
        await expect(html).toHaveClass(/\bdark\b/);
      }
    });
  });

  /** A theme's paint: a heading's text colour and a surface's background. */
  type Paint = { text: string; surface: string };

  async function paintOf(heading: Locator, surface: Locator): Promise<Paint> {
    await expect(heading).toBeVisible();
    await expect(surface).toBeVisible();
    return {
      text: await heading.evaluate((el) => getComputedStyle(el).color),
      surface: await surface.evaluate(
        (el) => getComputedStyle(el).backgroundColor,
      ),
    };
  }

  /** Each heading and surface a screen paints, changed by the theme. */
  function expectNewPaint(light: Paint[], dark: Paint[], where: string) {
    expect(light, where).toHaveLength(dark.length);
    light.forEach((paint, index) => {
      expect(paint.text, where).not.toBe(dark[index].text);
      expect(paint.surface, where).not.toBe(dark[index].surface);
    });
  }

  /**
   * The screens and the sheet this slice adds (R-037) and the company
   * redesign, each with the headings and the surfaces its theme paints: the
   * company page (its name over its numbers' card, then a report's card,
   * then the flag sheet open), the dashboard's Job platforms and Companies
   * cards, the Companies search (its ranking), Platforms, and the admin's
   * Flagged reports.
   */
  function themedScreens(phone: boolean): Array<{
    role: SeededRole;
    path: string;
    paint: (page: Page) => Promise<Paint[]>;
  }> {
    return [
      {
        role: "user",
        path: `/companies/view?id=${companyId}`,
        paint: async (page) => {
          const name = page.getByRole("heading", { level: 1, name: COMPANY });
          // The numbers first (Overview below md): the score's card, or
          // the card that says there is not enough data yet.
          const numbers = await paintOf(
            name,
            page
              .locator(
                '[data-slot="company-score"], [data-slot="company-metrics"][data-enough="false"]',
              )
              .first(),
          );
          // Below md the reports are on their own tab.
          if (phone) {
            await page
              .getByRole("tablist", { name: "Company sections" })
              .getByRole("tab", { name: /^Reports/ })
              .click();
          }
          // Then a report's card.
          const card = page.locator('[data-slot="company-report"]').first();
          const onPage = await paintOf(name, card);
          await card
            .getByRole("button", { name: phone ? "Report options" : "Flag" })
            .click();
          const sheet = page.getByRole("dialog", { name: "Flag this report" });
          const inSheet = await paintOf(
            sheet.getByRole("heading", { name: "Flag this report" }),
            sheet,
          );
          await sheet.getByRole("button", { name: "Cancel" }).click();
          await expect(sheet).toBeHidden();
          return [numbers, onPage, inSheet];
        },
      },
      {
        role: "user",
        path: "/dashboard",
        paint: async (page) => {
          // This spec's company has three users' applications: the
          // Companies card has a company to show.
          const platforms = page.getByRole("region", { name: "Job platforms" });
          const companies = page.getByRole("region", { name: "Companies" });
          return [
            await paintOf(
              platforms.getByRole("heading", { name: "Job platforms" }),
              platforms,
            ),
            await paintOf(
              companies.getByRole("heading", { name: "Companies" }),
              companies,
            ),
          ];
        },
      },
      {
        role: "user",
        path: "/companies",
        paint: async (page) => [
          await paintOf(
            page.getByRole("heading", { level: 1, name: "Companies" }),
            page.getByRole("region", { name: "Most applications" }),
          ),
        ],
      },
      {
        role: "user",
        path: "/insights/platforms",
        paint: async (page) => [
          await paintOf(
            page.getByRole("heading", { level: 1, name: "Job platforms" }),
            phone
              ? page.locator(
                  '[data-slot="phone-insights-platforms"] ul.ph-card-lg',
                )
              : page.locator(
                  '[data-slot="insights-platforms-desktop"] div:has(> table)',
                ),
          ),
        ],
      },
      {
        role: "admin",
        path: "/admin/flagged-reports",
        paint: async (page) => [
          await paintOf(
            page.getByRole("heading", { level: 1, name: "Flagged reports" }),
            page
              .locator(
                '[data-slot="flagged-report"], [data-slot="flagged-empty"]',
              )
              .first(),
          ),
        ],
      },
    ];
  }
});
