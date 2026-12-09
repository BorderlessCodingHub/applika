import { describe, expect, it } from "vitest";

import { funnel } from "./funnel";
import type { GeneralStats, StepConversion } from "@/services/types/statistics";

const GENERAL: GeneralStats = {
  total_applications: 34,
  conversion_rate: 50,
  offers: 2,
  denials: 9,
  active: 12,
};

function conversion(rows: Partial<Record<string, number>>): StepConversion[] {
  const row = (
    event_type: StepConversion["event_type"],
    interview_type: StepConversion["interview_type"],
    key: string,
  ): StepConversion => ({
    event_type,
    interview_type,
    conversion_rate: 0,
    total_applications: rows[key] ?? 0,
  });
  return [
    row("interview", "unknown", "unknown"),
    row("interview", "initial_screening", "screening"),
    row("interview", "technical", "technical"),
    row("interview", "final", "final"),
    row("offer", null, "offer"),
    row("denied", null, "denied"),
  ];
}

describe("funnel", () => {
  it("counts Applied from the total and the rest from their conversion rows, as whole percents", () => {
    expect(
      funnel(
        GENERAL,
        conversion({ screening: 17, technical: 9, offer: 2, unknown: 30 }),
      ),
    ).toEqual([
      { stage: "applied", count: 34, percent: 100 },
      { stage: "screening", count: 17, percent: 50 },
      { stage: "technical", count: 9, percent: 26 },
      { stage: "offer", count: 2, percent: 6 },
    ]);
  });

  it("reads 0% everywhere with no application", () => {
    expect(
      funnel({ ...GENERAL, total_applications: 0 }, conversion({})).map(
        (row) => row.percent,
      ),
    ).toEqual([0, 0, 0, 0]);
  });

  it("reads 0 for a stage the API left out", () => {
    expect(funnel(GENERAL, [])[1]).toEqual({
      stage: "screening",
      count: 0,
      percent: 0,
    });
  });
});
