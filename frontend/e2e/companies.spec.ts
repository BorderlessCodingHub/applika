import { expect, test, type APIRequestContext } from "@playwright/test";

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

/** Each seeded user's cookie, for the API calls a describe makes. */
const cookie = (role: SeededRole) => ({ Cookie: authCookieHeader(role) });

/**
 * A public company three seeded users applied to, so it is among the ten
 * with most applications (`GET /companies/top` counts a company once
 * `min_users`, 3 by default, different users applied); `drop` deletes the
 * applications and the company.
 */
function rankedCompany(name: string) {
  const roles: SeededRole[] = ["user", "admin", "discord"];
  const created: Array<{ role: SeededRole; id: string }> = [];
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  let id = "";

  async function seed(request: APIRequestContext) {
    const company = await request.post(apiUrl("/admin/companies"), {
      headers: cookie("admin"),
      data: { name, url: `https://${slug}.example` },
    });
    expect(company.ok(), await company.text()).toBeTruthy();
    id = ((await company.json()) as { id: string }).id;
    for (const role of roles) {
      const supports = await request.get(apiUrl("/supports"), {
        headers: cookie(role),
      });
      const platformId = (
        (await supports.json()) as { platforms: Array<{ id: string }> }
      ).platforms[0].id;
      const app = await request.post(apiUrl("/applications"), {
        headers: cookie(role),
        data: {
          company: id,
          platform_id: platformId,
          role: `Ranked role ${STAMP}`,
          mode: "active",
          application_date: new Date(Date.now() - 5 * 86_400_000)
            .toISOString()
            .slice(0, 10),
        },
      });
      expect(app.ok(), await app.text()).toBeTruthy();
      created.push({ role, id: ((await app.json()) as { id: string }).id });
    }
  }

  async function drop(request: APIRequestContext) {
    for (const { role, id: appId } of created.splice(0)) {
      await request.delete(apiUrl(`/applications/${appId}`), {
        headers: cookie(role),
      });
    }
    if (id) {
      await request.delete(apiUrl(`/admin/companies/${id}`), {
        headers: cookie("admin"),
      });
    }
  }

  return { seed, drop };
}

/**
 * The way in from Today (below md): the Companies card under the numbers
 * draws three of the ten companies with most applications. A company three
 * seeded users applied to is in that ten; the card links to the search,
 * whose back bar returns to Today, and a company opened from that search
 * returns to it.
 */
test.describe("Today's Companies card at 390×844", () => {
  test.use({ viewport: PHONE });

  const NAME = `Today Pick ${STAMP}`;
  const pick = rankedCompany(NAME);

  test.beforeAll(async ({ request }) => pick.seed(request));
  test.afterAll(async ({ request }) => pick.drop(request));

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
    // The pill's colour is never the only sign: the standing is in words.
    await expect(rows.first().getByRole("link")).toHaveAccessibleName(
      /Applika score: \d+ \((Above average|Average|Below average)\)/,
    );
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
    const ranking = page.getByRole("region", { name: "Most applications" });
    await expect(ranking).toContainText(NAME);

    // A company opened from here comes back here, and from here to Today.
    await ranking.getByRole("link", { name: new RegExp(NAME) }).click();
    await expect(
      page.getByRole("heading", { level: 1, name: NAME }),
    ).toBeVisible();
    const toSearch = page
      .getByRole("banner")
      .getByRole("link", { name: "Companies" });
    await expect(toSearch).toHaveAttribute(
      "href",
      /\/companies\/?\?from=today$/,
    );
    await toSearch.click();
    await page.waitForURL(/\/companies\/?\?from=today$/);

    const back = page.getByRole("banner").getByRole("link", { name: "Today" });
    await expect(back).toHaveAttribute("href", "/dashboard");
    await back.click();
    await page.waitForURL(/\/dashboard\/?$/);
  });
});

/**
 * At md and up (1280 wide, the common laptop): the dashboard's Companies
 * card shares a row with the Funnel, the Job platforms card wraps under
 * them, and See all opens the ranking beside what the score means.
 */
test.describe("the Companies card and the ranking at 1280", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  const NAME = `Desk Pick ${STAMP}`;
  const pick = rankedCompany(NAME);

  test.beforeAll(async ({ request }) => pick.seed(request));
  test.afterAll(async ({ request }) => pick.drop(request));

  test("the card beside the Funnel, then the ranking with each score in words", async ({
    page,
  }, testInfo) => {
    await loginAs(page, "user");
    await page.goto("/dashboard");

    const funnel = page.getByRole("region", { name: "Funnel" });
    const card = page.getByRole("region", { name: "Companies" });
    await expect(funnel).toBeVisible();
    await expect(card).toBeVisible();
    const rows = card.getByRole("listitem");
    await expect(rows).not.toHaveCount(0);
    expect(await rows.count()).toBeLessThanOrEqual(3);
    // One row, in halves: never a card alone on a full-width row.
    const funnelBox = (await funnel.boundingBox())!;
    const cardBox = (await card.boundingBox())!;
    expect(Math.abs(cardBox.y - funnelBox.y)).toBeLessThan(2);
    expect(Math.abs(cardBox.width - funnelBox.width)).toBeLessThan(2);
    // e2e-user has platform_insights: its card wraps under the two.
    const platforms = page.getByRole("region", { name: "Job platforms" });
    await expect(platforms).toBeVisible();
    expect((await platforms.boundingBox())!.y).toBeGreaterThan(
      funnelBox.y + funnelBox.height - 1,
    );
    await expectNoSidewaysScroll(page);
    await testInfo.attach("dashboard", {
      body: await page.screenshot({ fullPage: true }),
      contentType: "image/png",
    });

    const seeAll = card.getByRole("link", { name: "See all companies" });
    await expect(seeAll).toHaveAttribute("href", "/companies");
    await seeAll.click();
    await page.waitForURL(/\/companies\/?$/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Companies" }),
    ).toBeVisible();

    const ranking = page.getByRole("region", { name: "Most applications" });
    await expect(ranking).toContainText(/Platform average \d+/);
    const row = ranking.getByRole("link", { name: new RegExp(NAME) });
    await expect(row).toBeVisible();
    // The bar's colour is never the only sign: the standing is in words.
    await expect(row).toHaveAccessibleName(
      /3 applications.*Applika score: \d+ \((Above average|Average|Below average)\)/,
    );
    await expect(
      page.getByRole("heading", { name: "What the Applika score means" }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Why some companies show no numbers" }),
    ).toBeVisible();
    await expectNoSidewaysScroll(page);
    await testInfo.attach("ranking", {
      body: await page.screenshot({ fullPage: true }),
      contentType: "image/png",
    });

    await row.click();
    await expect(
      page.getByRole("heading", { level: 1, name: NAME }),
    ).toBeVisible();
    await expect(
      page
        .locator('[data-slot="company-desktop"]')
        .getByRole("link", { name: "Companies" }),
    ).toHaveAttribute("href", "/companies");
  });
});
