import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

import { apiUrl, authCookieHeader, loginAs } from "./support/auth";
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

function headers(role: "user" | "admin") {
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
// Stage reports (ADR-0029, PRD 0024 R-001..R-008, R-013, R-037): e2e-user
// is on the interview_reports beta list (the seed enrols it).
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
