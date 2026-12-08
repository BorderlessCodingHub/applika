"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { dueStage, lastStage } from "@/components/stage-report/report-form";
import type { TimelineEventSaved } from "@/components/timeline/timeline-event-form";
import type { TimelineEventView } from "@/components/timeline/timeline-types";
import { TIMELINE_QUERY_KEY } from "@/hooks/use-timeline";
import { toTimelineEventView, toTimelineEventViews } from "@/lib/timeline-view";
import { services } from "@/services/services";

/**
 * The log-update flow's steps (ADR-0029, R-002..R-005; board Main, flow
 * rules 1-7): the last stage's report when it is due, then the event form
 * (or the close form), then the new event's own report when it happened.
 * `waiting`: a save landed and the next step is being read.
 */
export type LogUpdateStep =
  | { kind: "due"; event: TimelineEventView }
  | { kind: "form" }
  | { kind: "waiting" }
  | { kind: "own"; event: TimelineEventView };

export interface LogUpdateFlowOptions {
  applicationId: string;
  /** Editing an event: no stage is asked first. */
  editing: boolean;
  /** The application's events, report statuses included. */
  events: readonly TimelineEventView[];
  /** The flow is over: saved, cancelled or dismissed. */
  onDone: () => void;
}

export interface LogUpdateFlow {
  step: LogUpdateStep;
  /** A stage was asked first: the form is step 2. */
  hadDue: boolean;
  /** Step 1 answered (shared or skipped): the form comes next. */
  dueAnswered: () => void;
  /** Step 1 dismissed (Esc, scrim, swipe): the update is cancelled, nothing saved (R-003). */
  cancel: () => void;
  /** The event form saved: its own report follows when it is due. */
  saved: (saved: TimelineEventSaved) => void;
  /** The event form closed (Cancel, or after a save). */
  formClosed: () => void;
  /** The last report sheet answered or was dismissed. */
  finish: () => void;
}

/** The report the save leaves due on the event just written, if any. */
async function ownReportDue(
  saved: TimelineEventSaved,
  applicationId: string,
  refresh: (applicationId: string) => Promise<TimelineEventView[]>,
): Promise<TimelineEventView | null> {
  if (saved.kind === "created") {
    return saved.event.report_status === "pending"
      ? toTimelineEventView(saved.event)
      : null;
  }
  if (saved.kind === "updated") {
    const now = toTimelineEventView(saved.event);
    // An interview logged Not yet that has now happened: its report next.
    return now.reportStatus === "pending" &&
      saved.previous.reportStatus === "not_yet"
      ? now
      : null;
  }
  if (!saved.outcome) return null;
  // Closed with an outcome: read the timeline again and report the newest
  // offer or denial (the close answers the application, not the event).
  const events = await refresh(applicationId);
  const outcome = lastStage(
    events.filter((event) => event.type !== "interview"),
  );
  return outcome?.reportStatus === "pending" ? outcome : null;
}

export function useLogUpdateFlow({
  applicationId,
  editing,
  events,
  onDone,
}: LogUpdateFlowOptions): LogUpdateFlow {
  const queryClient = useQueryClient();
  const [initialDue] = useState(() => (editing ? null : dueStage(events)));
  const [step, setStep] = useState<LogUpdateStep>(() =>
    initialDue ? { kind: "due", event: initialDue } : { kind: "form" },
  );
  const saving = useRef(false);
  const done = useRef(false);

  const finish = () => {
    if (done.current) return;
    done.current = true;
    onDone();
  };

  const refresh = async (id: string) => {
    const rows = await services.timeline.list(id);
    queryClient.setQueryData(TIMELINE_QUERY_KEY.list(id), rows);
    return toTimelineEventViews(rows);
  };

  return {
    step,
    hadDue: initialDue !== null,
    dueAnswered: () => setStep({ kind: "form" }),
    cancel: finish,
    saved: (saved) => {
      saving.current = true;
      setStep({ kind: "waiting" });
      void ownReportDue(saved, applicationId, refresh)
        .then((own) => {
          if (own) setStep({ kind: "own", event: own });
          else finish();
        })
        .catch(finish);
    },
    formClosed: () => {
      if (!saving.current) finish();
    },
    finish,
  };
}
