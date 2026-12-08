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
  await dialog.getByRole("button", { name: /add event/i }).click();
  await expect(dialog).toBeHidden({ timeout: 15_000 });

  await expect(
    page.getByText(new RegExp(`interview type:\\s*${DESK_NAME}`, "i")),
  ).toBeVisible({ timeout: 15_000 });
});
