import { expect, type Locator, type Page } from "@playwright/test";

/**
 * Stage reports (ADR-0029): `e2e-user` has the interview reports feature
 * (the seed enrols it), so an interview added on the web asks "Has it
 * happened?", and a stage that happened is followed by its report sheet.
 * Specs about something else answer and skip, so no stage stays due.
 */

/** Answers "Has it happened?" in the event form. */
export async function answerHappened(dialog: Locator, happened: boolean) {
  await dialog
    .getByRole("button", { name: happened ? "Yes, it's done" : "Not yet" })
    .click();
}

/** The stage report sheet now open (its "Skip this report" box). */
export function reportSheet(page: Page): Locator {
  return page
    .getByRole("dialog")
    .filter({ has: page.getByText("Skip this report", { exact: true }) });
}

/** Ticks Skip on the report sheet now open and continues. */
export async function skipReport(page: Page) {
  const sheet = reportSheet(page);
  await expect(sheet).toBeVisible({ timeout: 15_000 });
  await sheet.getByText("Skip this report", { exact: true }).click();
  await sheet.getByRole("button", { name: "Continue" }).click();
  await expect(sheet).toBeHidden({ timeout: 15_000 });
}
