import { describe, expect, it } from "vitest";

import {
  dueStage,
  initialReportForm,
  initialStage,
  isReportReady,
  lastStage,
  missingFields,
  stageRows,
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
    // An offer: how and negotiation, never a stage, a topic or a salary.
    expect(
      toStageReportPayload("offer", {
        ...form,
        how: "call",
        negotiation: "some",
      }),
    ).toEqual({ how: "call", negotiation: "some", difficulty: 2, notes: "ok" });
  });

  it("names an offer's and a denial's own missing answers (R-006)", () => {
    const empty = initialReportForm("other", STAGES);
    expect(missingFields("offer", empty)).toEqual([
      "offerHow",
      "negotiation",
      "difficulty",
      "note",
    ]);
    expect(missingFields("denied", { ...empty, how: "email" })).toEqual([
      "feedback",
      "difficulty",
      "note",
    ]);
    const denied = {
      ...empty,
      how: "email",
      feedback: "none",
      difficulty: 1,
      notes: "x",
    };
    expect(missingFields("denied", denied)).toEqual([]);
    expect(isReportReady("denied", denied)).toBe(true);
    expect(missingFields("offer", { ...empty, skip: true })).toEqual([]);
  });

  it("keeps an archived stage on the report that holds it, before Other (edge case 24)", () => {
    const report = {
      public_id: "p",
      kind: "interview" as const,
      skipped: false,
      stage_type: "cultural",
      stage_type_name_en: "Culture fit",
      stage_type_name_pt_br: "Fit cultural",
      stage_name: null,
      topics: ["SQL"],
      difficulty: 4,
      notes: "n",
      how: null,
      feedback: null,
      negotiation: null,
    };
    const rows = stageRows(STAGES, report);
    expect(rows.map((row) => row.key)).toEqual([
      "technical",
      "cultural",
      "other",
    ]);
    expect(rows[1]).toMatchObject({
      name_en: "Culture fit",
      name_pt_br: "Fit cultural",
    });
    expect(initialStage("technical", rows, report)).toBe("cultural");
    // A new report, or an active stage: the list as it is.
    expect(stageRows(STAGES).map((row) => row.key)).toEqual([
      "technical",
      "other",
    ]);
    expect(stageRows(STAGES, { ...report, stage_type: "technical" })).toEqual(
      STAGES,
    );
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
