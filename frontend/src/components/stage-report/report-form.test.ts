import { describe, expect, it } from "vitest";

import {
  dueStage,
  initialReportForm,
  isReportReady,
  lastStage,
  missingFields,
  toStageReportPayload,
} from "@/components/stage-report/report-form";
import type { TimelineEventView } from "@/components/timeline/timeline-types";
import type { ReportStageTypeRow } from "@/services/types/timeline";

const STAGES: ReportStageTypeRow[] = [
  {
    key: "technical",
    name_en: "Technical",
    name_pt_br: "Técnica",
    is_system: false,
    topics: [],
  },
  {
    key: "other",
    name_en: "Other",
    name_pt_br: "Outra",
    is_system: true,
    topics: [],
  },
];

function view(
  id: string,
  eventDate: string,
  reportStatus: TimelineEventView["reportStatus"],
  extra: Partial<TimelineEventView> = {},
): TimelineEventView {
  return {
    id,
    type: "interview",
    eventDate,
    createdAt: `${eventDate}T10:00:00Z`,
    reportStatus,
    ...extra,
  };
}

describe("report-form (ADR-0029, R-006, R-009)", () => {
  it("pre-fills the interview type's stage, Other when it is not active", () => {
    expect(initialReportForm("technical", STAGES).stageType).toBe("technical");
    expect(initialReportForm("final", STAGES).stageType).toBe("other");
  });

  it("re-opens a shared report with its answers; a skipped one empty", () => {
    const report = {
      public_id: "p",
      kind: "interview" as const,
      skipped: false,
      stage_type: "other",
      stage_name: "Panel",
      topics: ["SQL"],
      difficulty: 4,
      notes: "n",
      how: null,
      feedback: null,
      negotiation: null,
    };
    const form = initialReportForm("technical", STAGES, report);
    expect(form).toMatchObject({
      stageType: "other",
      stageName: "Panel",
      topics: ["SQL"],
      difficulty: 4,
    });
    expect(
      initialReportForm("technical", STAGES, { ...report, skipped: true })
        .topics,
    ).toEqual([]);
  });

  it("names what is missing until every marked field is filled", () => {
    const form = initialReportForm("other", STAGES);
    expect(missingFields("interview", form)).toEqual([
      "stageName",
      "topic",
      "difficulty",
      "note",
    ]);
    expect(isReportReady("interview", form)).toBe(false);
    const filled = {
      ...form,
      stageName: "Panel",
      topics: ["SQL"],
      difficulty: 3,
      notes: "x",
    };
    expect(isReportReady("interview", filled)).toBe(true);
    expect(isReportReady("interview", { ...form, skip: true })).toBe(true);
    expect(
      isReportReady("offer", {
        ...form,
        difficulty: 2,
        notes: "x",
        how: "call",
      }),
    ).toBe(false);
  });

  it("sends a skip alone, and each kind its own fields", () => {
    const form = {
      ...initialReportForm("technical", STAGES),
      topics: ["SQL"],
      difficulty: 2,
      notes: " ok ",
    };
    expect(toStageReportPayload("interview", { ...form, skip: true })).toEqual({
      skipped: true,
    });
    expect(toStageReportPayload("interview", form)).toEqual({
      stage_type: "technical",
      topics: ["SQL"],
      difficulty: 2,
      notes: "ok",
    });
    expect(
      toStageReportPayload("interview", {
        ...form,
        stageType: "other",
        stageName: " G ",
      }),
    ).toMatchObject({ stage_name: "G" });
    expect(
      toStageReportPayload("denied", {
        ...form,
        how: "email",
        feedback: "none",
      }),
    ).toEqual({ how: "email", feedback: "none", difficulty: 2, notes: "ok" });
  });

  it("asks only about the last stage, and only while it has no answer", () => {
    const events = [
      view("a", "2026-01-02", "pending"),
      view("b", "2026-01-05", "not_yet", { startTime: "10:00" }),
      view("c", "2026-01-05", "skipped"),
    ];
    // Same day: no start time comes first.
    expect(lastStage(events)?.id).toBe("b");
    expect(dueStage(events)?.id).toBe("b");
    expect(dueStage([events[0], events[2]])).toBeNull();
    expect(dueStage([])).toBeNull();
  });
});
