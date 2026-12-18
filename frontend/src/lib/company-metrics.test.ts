import { describe, expect, it } from "vitest";

import {
  NEAR_AVERAGE,
  TOP_COMPANIES_SHOWN,
  drawCompanies,
  scoreStanding,
} from "@/lib/company-metrics";

const TEN = Array.from({ length: 10 }, (_, index) => index);

describe("scoreStanding", () => {
  it("reads a score within NEAR_AVERAGE points of the average as on it", () => {
    expect(scoreStanding(40, 40)).toBe("near");
    expect(scoreStanding(40 + NEAR_AVERAGE, 40)).toBe("near");
    expect(scoreStanding(40 - NEAR_AVERAGE, 40)).toBe("near");
  });

  it("reads a score further up as above, further down as below", () => {
    expect(scoreStanding(40 + NEAR_AVERAGE + 1, 40)).toBe("above");
    expect(scoreStanding(40 - NEAR_AVERAGE - 1, 40)).toBe("below");
    expect(scoreStanding(49, 27)).toBe("above");
    expect(scoreStanding(0, 27)).toBe("below");
  });
});

describe("drawCompanies", () => {
  it("draws three different rows of the ten", () => {
    expect(TOP_COMPANIES_SHOWN).toBe(3);
    for (const seed of [0, 0.13, 0.5, 0.77, 0.999]) {
      const drawn = drawCompanies(TEN, seed);
      expect(drawn).toHaveLength(3);
      expect(new Set(drawn).size).toBe(3);
      for (const row of drawn) expect(TEN).toContain(row);
    }
  });

  it("draws the same rows for the same seed, so a re-render keeps the card still", () => {
    expect(drawCompanies(TEN, 0.42)).toEqual(drawCompanies(TEN, 0.42));
  });

  it("draws different rows across seeds, not always the first three", () => {
    const draws = new Set(
      [0.05, 0.25, 0.45, 0.65, 0.85].map((seed) =>
        drawCompanies(TEN, seed).join(","),
      ),
    );
    expect(draws.size).toBeGreaterThan(1);
    expect(draws.has("0,1,2") && draws.size === 1).toBe(false);
  });

  it("draws every row when there are fewer than three", () => {
    expect(drawCompanies([7, 8], 0.3).sort()).toEqual([7, 8]);
    expect(drawCompanies([], 0.3)).toEqual([]);
  });
});
