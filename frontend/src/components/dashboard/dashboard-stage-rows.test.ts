import { describe, expect, it } from "vitest";

import { buildConversionRows } from "./step-conversion-chart";
import { buildAvgDaysRows } from "./avg-days-per-step-chart";
import {
  stageLabel,
  stageShortLabel,
  timelineStages,
} from "@/components/timeline/timeline-options";
import { setInterviewTypeCatalog } from "@/lib/interview-type-label";
import {
  SEED_INTERVIEW_TYPE_ROWS,
  interviewTypeRow,
} from "@/test/interview-types";
import type { StepAvgDays, StepConversion } from "@/services/types/statistics";

/**
 * PRD 0008 / ADR 0012, AC5: "both charts render the 9 stage rows, labelled
 * from timeline-options". `ResponsiveContainer` reports zero size in jsdom
 * (recharts never renders bars/ticks there), so this pins the row-building
 * logic each chart feeds to recharts instead of asserting on painted SVG.
 */

describe("StepConversionChart row building", () => {
  it("renders the 9 seeded stages, in order", () => {
    const rows = buildConversionRows(undefined);
    expect(rows).toHaveLength(9);
    expect(rows.map((r) => r.shortLabel)).toEqual(
      timelineStages().map((s) =>
        stageShortLabel(s.eventType, s.interviewType),
      ),
    );
    expect(rows.map((r) => r.fullLabel)).toEqual(
      timelineStages().map((s) => stageLabel(s.eventType, s.interviewType)),
    );
  });

  it("fills a stage the API omitted with 0, not a missing bar", () => {
    const apiRows: StepConversion[] = [
      {
        event_type: "offer",
        interview_type: null,
        conversion_rate: 12,
        total_applications: 3,
      },
    ];
    const rows = buildConversionRows(apiRows);
    expect(rows).toHaveLength(9);
    const offerRow = rows.find((r) => r.fullLabel === "Offer");
    expect(offerRow).toMatchObject({
      conversion_rate: 12,
      total_applications: 3,
    });
    const untouched = rows.filter((r) => r.fullLabel !== "Offer");
    for (const row of untouched) {
      expect(row.conversion_rate).toBe(0);
      expect(row.total_applications).toBe(0);
    }
  });
});

describe("AvgDaysPerStepChart row building", () => {
  it("renders the 9 seeded stages, in order", () => {
    const rows = buildAvgDaysRows(undefined);
    expect(rows).toHaveLength(9);
    expect(rows.map((r) => r.shortLabel)).toEqual(
      timelineStages().map((s) =>
        stageShortLabel(s.eventType, s.interviewType),
      ),
    );
  });

  it("fills a stage the API omitted with 0 days", () => {
    const apiRows: StepAvgDays[] = [
      { event_type: "denied", interview_type: null, average_days: 4.5 },
    ];
    const rows = buildAvgDaysRows(apiRows);
    expect(rows).toHaveLength(9);
    const deniedRow = rows.find((r) => r.fullLabel === "Denied");
    expect(deniedRow?.average_days).toBe(4.5);
    const untouched = rows.filter((r) => r.fullLabel !== "Denied");
    for (const row of untouched) {
      expect(row.average_days).toBe(0);
    }
  });
});

describe("stage rows follow the managed interview types (ADR-0029)", () => {
  it("puts an admin-created type where the admins put it and drops an archived one", () => {
    // Sent after the seeds, sort_order 0 still leads: the admins' order.
    setInterviewTypeCatalog([
      ...SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "cultural" ? { ...row, archived: true } : row,
      ),
      interviewTypeRow({
        key: "pair_programming",
        name_en: "Pair programming",
        sort_order: 0,
      }),
    ]);

    const rows = buildConversionRows(undefined);

    expect(rows).toHaveLength(9);
    expect(rows[0].fullLabel).toBe("Interview - Pair programming");
    expect(rows[0].shortLabel).toBe("Pair programming");
    expect(rows.map((r) => r.fullLabel)).not.toContain("Interview - Cultural");
  });

  it("names a renamed seed on the axis and in the tooltip (R-026)", () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "initial_screening"
          ? { ...row, name_en: "Recruiter call" }
          : row,
      ),
    );

    const rows = buildAvgDaysRows(undefined);

    expect(rows[1].shortLabel).toBe("Recruiter call");
    expect(rows[1].fullLabel).toBe("Interview - Recruiter call");
    expect(rows.map((r) => r.shortLabel)).not.toContain("Screening");
  });

  it("names a seed's axis the same before and after the first answer lands", () => {
    const axis = () =>
      ["initial_screening", "hiring_manager"].map((key) =>
        stageShortLabel("interview", key),
      );

    setInterviewTypeCatalog([]);
    expect(axis()).toEqual(["Initial screening", "Hiring manager"]);
    setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS);
    expect(axis()).toEqual(["Initial screening", "Hiring manager"]);
  });

  it("keeps an archived type while the user has data in it", () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "cultural" ? { ...row, archived: true } : row,
      ),
    );
    const apiRows: StepAvgDays[] = [
      { event_type: "interview", interview_type: "cultural", average_days: 3 },
    ];

    const rows = buildAvgDaysRows(apiRows);

    expect(rows).toHaveLength(9);
    expect(
      rows.find((r) => r.fullLabel === "Interview - Cultural"),
    ).toMatchObject({
      average_days: 3,
    });
  });
});
