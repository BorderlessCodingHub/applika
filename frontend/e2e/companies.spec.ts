import { expect, test } from "@playwright/test";

import { apiUrl, authCookieHeader, loginAs } from "./support/auth";
import {
  PHONE,
  expectNoSidewaysScroll,
  expectPhoneTargets,
} from "./support/phone";

/**
 * The company search and the company's numbers on the real stack (ADR-0032):
 * an admin creates a public company, `e2e-user` (on the interview_reports
 * beta list) finds it, and with nobody's applications it says there is not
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
