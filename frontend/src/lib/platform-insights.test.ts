import { describe, expect, it } from "vitest";

import {
  cardPlatforms,
  sortPlatforms,
  wholePercent,
} from "@/lib/platform-insights";
import type { PlatformInsight } from "@/services/types/statistics";

function row(
  name: string,
  everyone: number | null,
  you: number | null,
  apps = you === null ? 0 : 1,
): PlatformInsight {
  return {
    platform_id: name,
    name,
    is_public: true,
    everyone:
      everyone === null
        ? null
        : { applications: 40, replied: 10, rate: everyone, users: 8 },
    you: you === null ? null : { applications: apps, replied: 0, rate: you },
  };
}

const ROWS = [
  row("LinkedIn", 0.18, 0.12, 21),
  row("Referral", 0.46, 0.5, 2),
  row("Company website", 0.27, 0.31, 9),
  row("Wellfound", 0.22, null),
  row("Programathor", null, 0, 1),
  row("Remotar", null, null),
];

const names = (rows: readonly PlatformInsight[]) => rows.map((r) => r.name);

describe("the Job platforms card's three (R-035)", () => {
  it("takes the three platforms the user used most", () => {
    const picked = cardPlatforms(ROWS);
    expect(names(picked.rows)).toEqual([
      "LinkedIn",
      "Company website",
      "Referral",
    ]);
    expect(picked.pick).toBe("used");
  });

  it("takes the three best overall when the user used none", () => {
    const none = ROWS.map((r) => ({ ...r, you: null }));
    const picked = cardPlatforms(none);
    expect(names(picked.rows)).toEqual([
      "Referral",
      "Company website",
      "Wellfound",
    ]);
    expect(picked.pick).toBe("best");
  });

  it("fills the rest with the best overall when the user used fewer than three", () => {
    const one = ROWS.map((r) =>
      r.name === "Programathor" ? r : { ...r, you: null },
    );
    const picked = cardPlatforms(one);
    expect(names(picked.rows)).toEqual([
      "Programathor",
      "Referral",
      "Company website",
    ]);
    // Its own subtitle: not "the platforms you use most" over rows the
    // user never applied on.
    expect(picked.pick).toBe("mixed");
  });

  it("never fills a row with a platform below the floor or one nobody used", () => {
    // Every public platform is listed (D12): most have no number at all.
    const sparse = [
      row("Programathor", null, 0, 1),
      row("Remotar", null, null),
      row("Gupy", null, null),
      row("Wellfound", 0.22, null),
    ];
    const picked = cardPlatforms(sparse);
    expect(names(picked.rows)).toEqual(["Programathor", "Wellfound"]);
    expect(picked.pick).toBe("mixed");

    const used = cardPlatforms(sparse.filter((r) => r.name !== "Wellfound"));
    expect(names(used.rows)).toEqual(["Programathor"]);
    expect(used.pick).toBe("used");

    const nothing = cardPlatforms([row("Remotar", null, null)]);
    expect(nothing).toEqual({ rows: [], pick: "best" });
  });

  it("is empty with no platform", () => {
    expect(cardPlatforms([])).toEqual({ rows: [], pick: "best" });
  });
});

describe("the Platforms page's order (R-035)", () => {
  it("sorts best for everyone first, below the floor last", () => {
    expect(names(sortPlatforms(ROWS, "best"))).toEqual([
      "Referral",
      "Company website",
      "Wellfound",
      "LinkedIn",
      "Programathor",
      "Remotar",
    ]);
  });

  it("sorts most used by the user, never used last", () => {
    expect(names(sortPlatforms(ROWS, "mostUsed"))).toEqual([
      "LinkedIn",
      "Company website",
      "Referral",
      "Programathor",
      "Wellfound",
      "Remotar",
    ]);
  });
});

describe("whole percentages", () => {
  it.each([
    [0, 0],
    [0.184, 18],
    [0.185, 19],
    [1, 100],
    [1.2, 100],
  ])("%s is %s%%", (rate, percent) => {
    expect(wholePercent(rate)).toBe(percent);
  });
});
