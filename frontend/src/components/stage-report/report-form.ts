/**
 * The report sheet's state, pure (ADR-0029, R-006..R-011): what a fresh or
 * a re-opened report holds, whether every marked field is filled, what the
 * hint says is missing, and the body `PUT …/report` sends. Also the stage
 * the log-update flow asks about first (R-003, R-005).
 */

import type { TimelineEventView } from "@/components/timeline/timeline-types";
import type {
  OwnReport,
  ReportKind,
  ReportStageTypeRow,
  StageReportPayload,
} from "@/services/types/timeline";

/** The system stage type: always last, always needs a stage name (D7). */
export const OTHER_STAGE = "other";
export const MAX_TOPICS = 8;
export const MAX_TOPIC_LENGTH = 40;
export const MAX_STAGE_NAME = 40;
export const MAX_NOTES = 1000;
export const DIFFICULTY_LEVELS = [1, 2, 3, 4, 5] as const;

export const OFFER_HOW = [
  "call",
  "email",
  "meeting",
  "platform_message",
] as const;
export const DENIED_HOW = [
  "email",
  "call",
  "platform_message",
  "in_interview",
  "no_answer",
] as const;
export const NEGOTIATION = ["yes", "some", "no", "didnt_try"] as const;
export const DENIED_FEEDBACK = ["specific", "generic", "none"] as const;

export interface ReportFormState {
  /** Interview: the chosen stage type key. */
  stageType: string;
  stageName: string;
  /** Interview: the chosen topics, in the order picked. */
  topics: string[];
  /** Interview: topics the user typed, offered as chips beside the suggestions. */
  extraTopics: string[];
  /** 0: not chosen yet. */
  difficulty: number;
  notes: string;
  how: string;
  negotiation: string;
  feedback: string;
  skip: boolean;
}

export function reportKind(event: TimelineEventView): ReportKind {
  return event.type;
}

/**
 * A fresh form for `event`: the stage pre-filled from its interview type
 * (`prefill`, Other when it names no active stage), nothing else chosen;
 * a shared report re-opened shows its own answers. A skipped one opens
 * empty: "Report it after all".
 */
export function initialReportForm(
  prefill: string,
  stages: readonly ReportStageTypeRow[],
  report?: OwnReport | null,
): ReportFormState {
  const active = stages.some((stage) => stage.key === prefill);
  const base: ReportFormState = {
    stageType: active || stages.length === 0 ? prefill : OTHER_STAGE,
    stageName: "",
    topics: [],
    extraTopics: [],
    difficulty: 0,
    notes: "",
    how: "",
    negotiation: "",
    feedback: "",
    skip: false,
  };
  if (!report || report.skipped) return base;
  return {
    ...base,
    stageType: report.stage_type ?? base.stageType,
    stageName: report.stage_name ?? "",
    topics: [...report.topics],
    extraTopics: [...report.topics],
    difficulty: report.difficulty ?? 0,
    notes: report.notes ?? "",
    how: report.how ?? "",
    negotiation: report.negotiation ?? "",
    feedback: report.feedback ?? "",
  };
}

export type MissingField = "stageName" | "topic" | "difficulty" | "note";

/** The marked fields still empty, in the order the sheet shows them. */
export function missingFields(
  kind: ReportKind,
  form: ReportFormState,
): MissingField[] {
  if (form.skip) return [];
  const missing: MissingField[] = [];
  if (kind === "interview") {
    if (form.stageType === OTHER_STAGE && !form.stageName.trim()) {
      missing.push("stageName");
    }
    if (form.topics.length === 0) missing.push("topic");
  }
  if (form.difficulty === 0) missing.push("difficulty");
  if (!form.notes.trim()) missing.push("note");
  return missing;
}

/** An offer or denial still needs its own two answers. */
function outcomeAnswered(kind: ReportKind, form: ReportFormState): boolean {
  if (kind === "offer") return Boolean(form.how && form.negotiation);
  if (kind === "denied") return Boolean(form.how && form.feedback);
  return true;
}

/** The button is on: every marked field is filled, or Skip is ticked. */
export function isReportReady(
  kind: ReportKind,
  form: ReportFormState,
): boolean {
  if (form.skip) return true;
  return missingFields(kind, form).length === 0 && outcomeAnswered(kind, form);
}

/** The body of `PUT /applications/{id}/timeline/{event_id}/report`. */
export function toStageReportPayload(
  kind: ReportKind,
  form: ReportFormState,
): StageReportPayload {
  if (form.skip) return { skipped: true };
  const common = { difficulty: form.difficulty, notes: form.notes.trim() };
  if (kind === "offer") {
    return {
      how: form.how as (typeof OFFER_HOW)[number],
      negotiation: form.negotiation as (typeof NEGOTIATION)[number],
      ...common,
    };
  }
  if (kind === "denied") {
    return {
      how: form.how as (typeof DENIED_HOW)[number],
      feedback: form.feedback as (typeof DENIED_FEEDBACK)[number],
      ...common,
    };
  }
  return {
    stage_type: form.stageType,
    ...(form.stageType === OTHER_STAGE
      ? { stage_name: form.stageName.trim() }
      : {}),
    topics: form.topics,
    ...common,
  };
}

/** The timeline's own order: date, start time (none first), logged at. */
function timelineKey(event: TimelineEventView): string {
  return [
    event.eventDate.slice(0, 10),
    event.startTime ? `1${event.startTime}` : "0",
    event.createdAt ?? "",
  ].join("|");
}

/** The event that comes last on the timeline, as the API counts it. */
export function lastStage(
  events: readonly TimelineEventView[],
): TimelineEventView | null {
  let last: TimelineEventView | null = null;
  for (const event of events) {
    if (!last || timelineKey(event) > timelineKey(last)) last = event;
  }
  return last;
}

/**
 * The stage to ask about before the next update or the close: the last one,
 * while it has no answer (logged Not yet, or happened with neither a report
 * nor a skip). An earlier stage still due never blocks (PRD 0024 edge case).
 */
export function dueStage(
  events: readonly TimelineEventView[],
): TimelineEventView | null {
  const last = lastStage(events);
  if (!last) return null;
  return last.reportStatus === "pending" || last.reportStatus === "not_yet"
    ? last
    : null;
}
