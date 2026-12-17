import { expect, test } from "@playwright/test";

import {
  apiUrl,
  authCookieHeader,
  loginAs,
  type SeededRole,
} from "./support/auth";
import {
  PHONE,
  expectNoSidewaysScroll,
  expectPhoneTargets,
} from "./support/phone";

/**
 * The company search and the company's numbers on the real stack (ADR-0032):
 * an admin creates a public company, `e2e-user` (no feature needed,
 * ADR-0033) finds it, and with nobody's applications it says there is not
 * enough data. The numbers above the floor are the API's integration tests.
 */
const STAMP = Date.now();
const COMPANY = `Zeta Search ${STAMP}`;

let companyId = "";

test.describe("at 390×844", () => {
  test.use({ viewport: PHONE });

  test.beforeAll(async ({ request }) => {
    const company = await request.post(apiUrl("/admin/companies"), {
      headers: { Cookie: authCookieHeader("admin") },
      data: { name: COMPANY, url: `https://search-${STAMP}.example` },
    });
    expect(company.ok(), await company.text()).toBeTruthy();
    companyId = ((await company.json()) as { id: string }).id;
  });

  test.afterAll(async ({ request }) => {
    if (companyId) {
      await request.delete(apiUrl(`/admin/companies/${companyId}`), {
        headers: { Cookie: authCookieHeader("admin") },
      });
    }
  });

  test("search a company and open its page", async ({ page }, testInfo) => {
    await loginAs(page, "user");
    await page.goto("/companies");

    await page
      .getByRole("searchbox", { name: "Search companies" })
      .fill(`zeta search ${STAMP}`);
    const row = page.getByRole("link", { name: COMPANY });
    await expect(row).toBeVisible();
    await expectNoSidewaysScroll(page);
    await expectPhoneTargets(page);
    await testInfo.attach("search", {
      body: await page.screenshot(),
      contentType: "image/png",
    });

    await row.click();
    await expect(
      page.getByRole("heading", { level: 1, name: COMPANY }),
    ).toBeVisible();
    await expect(page.getByText("Not enough data yet")).toBeVisible();
    await expect(page.getByRole("link", { name: "Companies" })).toHaveAttribute(
      "href",
      /\/companies\/?$/,
    );
    await expectNoSidewaysScroll(page);
    await testInfo.attach("company", {
      body: await page.screenshot(),
      contentType: "image/png",
    });
  });
});

/**
 * The way in from Today (below md): the Companies card under the numbers
 * draws three of the ten companies with most applications. A company three
 * seeded users applied to is in that ten; the card links to the search,
 * whose back bar returns to Today.
 */
test.describe("Today's Companies card at 390×844", () => {
  test.use({ viewport: PHONE });

  const NAME = `Today Pick ${STAMP}`;
  const ROLES: SeededRole[] = ["user", "admin", "discord"];
  const created: Array<{ role: SeededRole; id: string }> = [];
  let pickId = "";

  const cookie = (role: SeededRole) => ({ Cookie: authCookieHeader(role) });

  test.beforeAll(async ({ request }) => {
    const company = await request.post(apiUrl("/admin/companies"), {
      headers: cookie("admin"),
      data: { name: NAME, url: `https://today-${STAMP}.example` },
    });
    expect(company.ok(), await company.text()).toBeTruthy();
    pickId = ((await company.json()) as { id: string }).id;
    for (const role of ROLES) {
      const supports = await request.get(apiUrl("/supports"), {
        headers: cookie(role),
      });
      const platformId = (
        (await supports.json()) as { platforms: Array<{ id: string }> }
      ).platforms[0].id;
      const app = await request.post(apiUrl("/applications"), {
        headers: cookie(role),
        data: {
          company: pickId,
          platform_id: platformId,
          role: `Today role ${STAMP}`,
          mode: "active",
          application_date: new Date(Date.now() - 5 * 86_400_000)
            .toISOString()
            .slice(0, 10),
        },
      });
      expect(app.ok(), await app.text()).toBeTruthy();
      created.push({ role, id: ((await app.json()) as { id: string }).id });
    }
  });

  test.afterAll(async ({ request }) => {
    for (const { role, id } of created) {
      await request.delete(apiUrl(`/applications/${id}`), {
        headers: cookie(role),
      });
    }
    if (pickId) {
      await request.delete(apiUrl(`/admin/companies/${pickId}`), {
        headers: cookie("admin"),
      });
    }
  });

  test("three of the top ten under the numbers; See all opens the search, which goes back to Today", async ({
    page,
  }, testInfo) => {
    await loginAs(page, "user");
    await page.goto("/dashboard");

    const card = page.getByRole("region", { name: "Companies" });
    await expect(card).toBeVisible();
    const rows = card.getByRole("listitem");
    await expect(rows).not.toHaveCount(0);
    expect(await rows.count()).toBeLessThanOrEqual(3);
    await expectPhoneTargets(page);
    await expectNoSidewaysScroll(page);
    await testInfo.attach("today", {
      body: await card.screenshot(),
      contentType: "image/png",
    });

    await card.getByRole("link", { name: "See all companies" }).click();
    await page.waitForURL(/\/companies\/?\?from=today$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Companies" }),
    ).toBeVisible();
    // The company three users applied to is in the ranking.
    await expect(
      page.getByRole("region", { name: "Most applications" }),
    ).toContainText(NAME);
    const back = page.getByRole("banner").getByRole("link", { name: "Today" });
    await expect(back).toHaveAttribute("href", "/dashboard");
    await back.click();
    await page.waitForURL(/\/dashboard\/?$/);
  });
});
