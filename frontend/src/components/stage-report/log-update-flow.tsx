"use client";

import { ReportSheet } from "@/components/stage-report/report-sheet";
import { useLogUpdateFlow } from "@/components/stage-report/use-log-update-flow";
import {
  TimelineEventForm,
  type TimelineEventFormProps,
} from "@/components/timeline/timeline-event-form";
import { useHasFeature } from "@/hooks/use-features";
import { useTimeline } from "@/hooks/use-timeline";
import { toTimelineEventViews } from "@/lib/timeline-view";

export interface LogUpdateFlowProps extends TimelineEventFormProps {
  /** The company, for the line under a report sheet's title. */
  companyName?: string | null;
}

/**
 * Log update, Edit event and Close application, with stage reports
 * (ADR-0029). Without `interview_reports` it is `TimelineEventForm` as it
 * always was. With it (boards Main/DeskReport, NotYet, ClosePending):
 *
 * 1. the last stage's report when it has no answer, before an update or a
 *    close (R-003, R-005); dismissing it cancels and saves nothing;
 * 2. the event form, which asks "Has it happened?" on an interview (R-001);
 * 3. the new event's own report when it happened, an offer or a denial
 *    always (R-002, R-004); after a close with an outcome, the newest
 *    outcome event's.
 *
 * Each report saves on its own button; the event saves with its form.
 * Nothing shows until the features answer (the shell has them cached): the
 * plain form must not open and then give way to the flow, losing what was
 * typed and saving without "Has it happened?".
 */
export function LogUpdateFlow(props: LogUpdateFlowProps) {
  const { has, isLoading } = useHasFeature("interview_reports");
  if (isLoading) return null;
  if (!has) return <TimelineEventForm {...props} />;
  if (!props.open) return null;
  return <ReportFlowSession {...props} />;
}

/** One opening of the flow: waits for the timeline, then runs the steps. */
function ReportFlowSession(props: LogUpdateFlowProps) {
  const timeline = useTimeline(props.applicationId);
  if (timeline.isPending) return null;
  return (
    <ReportFlowSteps
      {...props}
      events={toTimelineEventViews(timeline.data ?? [])}
    />
  );
}

function ReportFlowSteps({
  companyName,
  events,
  ...form
}: LogUpdateFlowProps & {
  events: ReturnType<typeof toTimelineEventViews>;
}) {
  const purpose = form.purpose ?? "event";
  const flow = useLogUpdateFlow({
    applicationId: form.applicationId,
    editing: purpose === "event" && Boolean(form.event),
    events,
    onDone: () => form.onOpenChange(false),
  });
  const { step } = flow;
  const firstIndex = flow.hadDue ? 2 : 1;
  const total = firstIndex + 1;

  return (
    <>
      {step.kind === "due" ? (
        <ReportSheet
          open
          onOpenChange={(open) => {
            if (!open) flow.cancel();
          }}
          applicationId={form.applicationId}
          event={step.event}
          context={purpose === "close" ? "beforeClose" : "beforeUpdate"}
          step={{ index: 1, total: purpose === "close" ? 2 : 3 }}
          companyName={companyName}
          onAnswered={flow.dueAnswered}
        />
      ) : null}
      <TimelineEventForm
        {...form}
        open={step.kind === "form"}
        onOpenChange={(open) => {
          if (!open) flow.formClosed();
        }}
        reportStep={{ hasDue: flow.hadDue, first: events.length === 0 }}
        onSaved={flow.saved}
      />
      {step.kind === "own" ? (
        <ReportSheet
          open
          onOpenChange={(open) => {
            if (!open) flow.finish();
          }}
          applicationId={form.applicationId}
          event={step.event}
          context="thisUpdate"
          step={{ index: total, total }}
          companyName={companyName}
          onAnswered={flow.finish}
        />
      ) : null}
    </>
  );
}
