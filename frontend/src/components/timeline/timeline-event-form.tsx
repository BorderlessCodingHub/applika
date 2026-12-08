"use client";

import { useEffect, useMemo } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { isAxiosError } from "axios";
import { useForm, useWatch } from "react-hook-form";
import { Loader2, Save } from "lucide-react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import { FINALIZE_DIALOG_COPY } from "@/components/applications/application-close-copy";
import {
  TIMELINE_COPY,
  TIMEZONE_COPY,
} from "@/components/timeline/timeline-copy";
import { DeniedReasonSelect } from "@/components/timeline/denied-reason-select";
import { EventTypeSelector } from "@/components/timeline/event-type-selector";
import { InterviewTypeSelect } from "@/components/timeline/interview-type-select";
import {
  CLOSE_TYPE_OPTIONS,
  CURRENCY_OPTIONS,
  DEFAULT_DENIED_REASON,
  DEFAULT_INTERVIEW_TYPE,
} from "@/components/timeline/timeline-options";
import { SalaryPeriodToggle } from "@/components/timeline/salary-period-toggle";
import { TimelineEventDialog } from "@/components/timeline/timeline-event-dialog";
import { TimelineEventFormFields } from "@/components/timeline/timeline-event-form-fields";
import {
  emptyCloseValues,
  emptyTimelineEventValues,
  timelineEventSchema,
  timelineEventToFormValues,
  toFinalizeOutcomePayload,
  toTimelineEventPayload,
  type TimelineEventCloseValues,
  type TimelineEventFormValues,
} from "@/components/timeline/timeline-event-schema";
import {
  type DeniedReason,
  type InterviewType,
  type OfferSalaryPeriod,
  type TimelineEventView,
} from "@/components/timeline/timeline-types";
import { TimezoneSelect } from "@/components/timeline/timezone-select";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePickerInput } from "@/components/ui/date-picker";
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { word } from "@/i18n/translator";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { RequiredMark } from "@/components/stage-report/required-mark";
import { SEG_CLASS, segItemClass } from "@/components/stage-report/report-ui";
import type { TimelineEvent } from "@/services/types/timeline";
import { useCreateTimelineEvent } from "@/hooks/use-create-timeline-event";
import { useFinalizeApplication } from "@/hooks/use-finalize-application";
import { useInterviewTypes } from "@/hooks/use-interview-types";
import { useUpdateTimelineEvent } from "@/hooks/use-update-timeline-event";
import { getApiError } from "@/lib/api-client";

const FORM_ID = "timeline-event-form";

/**
 * Why the dialog opened: `event` is Add event (no `event`) or Edit event (an
 * `event`); `close` is the flag on an application row — close the
 * application, with no outcome (None) or with an Offer or Denied event.
 */
export type TimelineEventFormPurpose = "event" | "close";

/** What the dialog is doing, derived from `purpose` and `event`. */
export type TimelineEventFormMode = "create" | "edit" | "close";

export interface TimelineEventFormProps {
  /** Application the event belongs to. */
  applicationId: string;
  /** Controlled dialog open state. */
  open: boolean;
  /** Controlled open-change handler. */
  onOpenChange: (open: boolean) => void;
  /**
   * `"event"` (default): Add event or Edit event. `"close"`: the close
   * dialog — None, Offer and Denied (never Interview), opens on None, and
   * saving always closes the application through
   * `POST /applications/{id}/finalize`. `event` is ignored when closing.
   */
  purpose?: TimelineEventFormPurpose;
  /** When set, the dialog edits this event; when null/undefined it creates one. */
  event?: TimelineEventView | null;
  /**
   * The application's OTHER events (every event but the one being edited),
   * used to enforce R-030: `initial_screening` is disabled in the interview
   * type select once the application already has one.
   */
  otherEvents: TimelineEventView[];
  /** See `TimelineEventDialog`'s `onCloseAutoFocus` (the phone screens use it). */
  onCloseAutoFocus?: (event: Event) => void;
  /**
   * Set by the log-update flow for a user with the interview reports
   * feature (ADR-0029): asks "Has it happened?" on an interview (required
   * when adding), says what the report step does next, and shows where
   * this step sits. Absent: the form is exactly as before.
   */
  reportStep?: ReportStep;
  /** A save landed (before the dialog closes): the flow's next step. */
  onSaved?: (saved: TimelineEventSaved) => void;
}

/** Where the event step sits in the log-update flow. */
export interface ReportStep {
  /** A due stage was asked about first (step 1). */
  hasDue: boolean;
  /** The application has no event yet. */
  first: boolean;
}

/** What a save did, for the log-update flow. */
export type TimelineEventSaved =
  | { kind: "created"; event: TimelineEvent }
  | { kind: "updated"; event: TimelineEvent; previous: TimelineEventView }
  | { kind: "closed"; outcome: boolean };

/**
 * The one timeline-event dialog (PRD 0008, ADR 0012, PRD 0016): Add event,
 * Edit event, and the flag's Close application. Owns the react-hook-form
 * control (zod discriminated union keyed on `event_type`), the create/update/
 * finalize mutation, and the toasts. Drops one controlled `FormField` into
 * each `TimelineEventFormFields` slot; the interview type group is revealed by
 * the watched `event_type === "interview"` and the Offer salary group by
 * `event_type === "offer"` — each group's fields are only sent for their type.
 *
 * Close mode (`purpose="close"`) offers None, Offer and Denied with the line
 * under the chips explaining the pick, opens on None, and shows no checkbox:
 * it always closes. None shows no other field and sends a bodyless finalize;
 * Offer or Denied send the outcome body (`toFinalizeOutcomePayload`), which
 * records the event and closes in one commit. A save that closes caps the
 * date at today.
 *
 * Add event with an Offer or Denied shows the "Close the application" box in
 * the footer, before Cancel, ticked on every open. Ticked, the save is that
 * same one finalize request; unticked (or an Interview, which never shows
 * the box), it is `POST /applications/{id}/timeline` as before. The box
 * lives in the footer, outside the `<form>`, so `<Form>` wraps the whole
 * dialog. Edit event shows no box and never closes.
 *
 * R-030/R-032 and the `interview_type` field sit on top of the base event
 * form.
 */
export function TimelineEventForm({
  applicationId,
  open,
  onOpenChange,
  purpose = "event",
  event,
  otherEvents,
  onCloseAutoFocus,
  reportStep,
  onSaved,
}: TimelineEventFormProps) {
  const mode: TimelineEventFormMode =
    purpose === "close" ? "close" : event ? "edit" : "create";
  const t = useTranslations("timeline.form");
  const tr = useTranslations("stageReport");
  const reports = reportStep !== undefined;
  const createEvent = useCreateTimelineEvent();
  const updateEvent = useUpdateTimelineEvent();
  const finalizeApplication = useFinalizeApplication();
  // ADR-0029: the picker offers the managed types as the API has them now,
  // so an admin's change reaches it at once (staleTime 0, refetch on open).
  useInterviewTypes();

  const defaults = useMemo<TimelineEventFormValues>(() => {
    const values =
      mode === "close"
        ? emptyCloseValues()
        : event
          ? timelineEventToFormValues(event)
          : emptyTimelineEventValues();
    // "Has it happened?" exists with the reports feature only: without it
    // nothing is asked and nothing is sent (R-001, ADR-0018).
    return {
      ...values,
      occurred: reports ? (values.occurred ?? "") : "",
      occurred_required: reports && mode === "create",
    } as TimelineEventFormValues;
  }, [mode, event, reports]);

  const form = useForm<TimelineEventFormValues>({
    resolver: zodResolver(timelineEventSchema),
    defaultValues: defaults,
  });

  // Re-seed the form each time the dialog opens (or the edited event changes) so
  // a reused dialog instance never carries stale values between opens. The
  // close dialog reseeds fresh values (today's date) on every open, so it
  // always opens on None.
  useEffect(() => {
    if (!open) return;
    form.reset(
      mode === "close"
        ? ({
            ...emptyCloseValues(),
            occurred: "",
            occurred_required: false,
          } as TimelineEventFormValues)
        : defaults,
    );
  }, [open, mode, defaults, form]);

  const isSaving =
    createEvent.isPending ||
    updateEvent.isPending ||
    finalizeApplication.isPending;
  const eventType = useWatch({ control: form.control, name: "event_type" });
  const closeApplication = useWatch({
    control: form.control,
    name: "close_application",
  });
  const occurred = useWatch({ control: form.control, name: "occurred" });
  const isNone = eventType === "none";
  const isInterview = eventType === "interview";
  const isOffer = eventType === "offer";
  const isDenied = eventType === "denied";
  // Saving closes the application: always in the close dialog, and for an
  // Offer or Denied whose `close_application` is set. Closing with an event
  // records a day that already happened, so its date stops at today.
  const showsCloseBox = mode === "create" && (isOffer || isDenied);
  const closesWithEvent =
    (isOffer || isDenied) &&
    (mode === "close" || (mode === "create" && closeApplication));
  const isClosing = mode === "close" || closesWithEvent;

  // Where this step sits in the log-update flow (boards Main, NotYet,
  // ClosePending): the earlier stage's report was step 1; a report on this
  // event follows when it happened (an offer or denial always has).
  // Unanswered counts as "a report may follow", as the board counts it;
  // only Not yet takes the last step away.
  const reportFollows = isInterview ? occurred !== "no" : isOffer || isDenied;
  const stepIndex = reportStep?.hasDue ? 2 : 1;
  const eyebrow =
    !reportStep || mode === "edit"
      ? undefined
      : mode === "create" && reportStep.first && !reportStep.hasDue
        ? tr("eyebrow.firstUpdate")
        : tr(mode === "close" ? "eyebrow.close" : "eyebrow.newUpdate", {
            index: stepIndex,
            total: stepIndex + (reportFollows ? 1 : 0),
          });

  // The interview type select shows "Unknown" the moment event_type becomes
  // "interview" (the display falls back to DEFAULT_INTERVIEW_TYPE when the
  // field is blank — see InterviewTypeSelect), but nothing writes that default
  // back into form state until the user actually touches the select. Seed it
  // explicitly so a save with the select left untouched still carries a valid
  // "unknown" rather than failing validation on a blank value.
  useEffect(() => {
    if (isInterview && !form.getValues("interview_type")) {
      form.setValue("interview_type", DEFAULT_INTERVIEW_TYPE, {
        shouldValidate: false,
      });
    }
  }, [isInterview, form]);

  // Same pattern as interview_type above, for the denied reason select:
  // seed "unknown" the moment event_type becomes "denied" so a
  // save with the select left untouched still carries a valid default.
  useEffect(() => {
    if (isDenied && !form.getValues("denied_reason")) {
      form.setValue("denied_reason", DEFAULT_DENIED_REASON, {
        shouldValidate: false,
      });
    }
  }, [isDenied, form]);

  // R-030: at most one initial-screening interview per application. The other
  // events (this one excluded) decide whether the option is disabled.
  const hasOtherInitialScreening = otherEvents.some(
    (other) =>
      other.type === "interview" && other.interviewType === "initial_screening",
  );
  const interviewTypeDisabledValues = hasOtherInitialScreening
    ? (["initial_screening"] as const)
    : [];

  // A legacy offer recorded per hour has no monthly/annually selection: the
  // toggle then shows nothing selected and the zod enum blocks save.
  const isLegacyHourlyOffer =
    mode === "edit" &&
    event?.type === "offer" &&
    event.salaryPeriod === "hourly";

  const onInvalid = () => {
    toast.error(
      isClosing
        ? word("timeline.toasts.fixBeforeClosing")
        : word("timeline.toasts.fixBeforeSaving"),
    );
  };

  const closeWith = (values: TimelineEventCloseValues) => {
    finalizeApplication.mutate(
      { applicationId, payload: toFinalizeOutcomePayload(values) },
      {
        onSuccess: () => {
          toast.success(word("timeline.toasts.closed"));
          onSaved?.({ kind: "closed", outcome: values.event_type !== "none" });
          onOpenChange(false);
        },
        onError: (error) => {
          toast.error(
            isAxiosError(error)
              ? getApiError(error)
              : word("timeline.toasts.closeFailed"),
          );
        },
      },
    );
  };

  const onValid = (values: TimelineEventFormValues) => {
    if (
      values.event_type === "none" ||
      (values.event_type !== "interview" &&
        (mode === "close" || (mode === "create" && values.close_application)))
    ) {
      closeWith(values);
      return;
    }

    // A non-interview event never sends a schedule — the payload builder
    // needs only the current form values, not the original stored event; see
    // the schema module's doc comment.
    const payload = toTimelineEventPayload(values);

    if (mode === "create") {
      createEvent.mutate(
        { applicationId, payload },
        {
          onSuccess: (created) => {
            toast.success(word("timeline.toasts.added"));
            onSaved?.({ kind: "created", event: created });
            onOpenChange(false);
          },
          onError: (error) => {
            toast.error(
              isAxiosError(error)
                ? getApiError(error)
                : word("timeline.toasts.addFailed"),
            );
          },
        },
      );
      return;
    }

    updateEvent.mutate(
      { applicationId, eventId: event!.id, payload },
      {
        onSuccess: (updated) => {
          toast.success(word("timeline.toasts.updated"));
          onSaved?.({ kind: "updated", event: updated, previous: event! });
          onOpenChange(false);
        },
        onError: (error) => {
          toast.error(
            isAxiosError(error)
              ? getApiError(error)
              : word("timeline.toasts.updateFailed"),
          );
        },
      },
    );
  };

  const onSubmit = form.handleSubmit(onValid, onInvalid);

  return (
    <Form {...form}>
      <TimelineEventDialog
        open={open}
        onOpenChange={onOpenChange}
        mode={mode}
        eyebrow={eyebrow}
        onCloseAutoFocus={onCloseAutoFocus}
        footer={
          <>
            {showsCloseBox ? (
              <FormField
                control={form.control}
                name="close_application"
                render={({ field }) => (
                  <FormItem className="basis-full grid-cols-[auto_1fr] items-center gap-y-0.5 sm:mr-auto sm:basis-auto">
                    <FormControl>
                      <Checkbox
                        ref={field.ref}
                        name={field.name}
                        checked={field.value}
                        onCheckedChange={(checked) =>
                          field.onChange(checked === true)
                        }
                        onBlur={field.onBlur}
                        disabled={isSaving}
                      />
                    </FormControl>
                    <FormLabel>{t("closeApplication")}</FormLabel>
                    <FormDescription className="col-start-2">
                      {t("closeApplicationHint")}
                    </FormDescription>
                  </FormItem>
                )}
              />
            ) : null}
            <Button
              type="button"
              variant="outline"
              disabled={isSaving}
              onClick={() => onOpenChange(false)}
            >
              {FINALIZE_DIALOG_COPY.cancel}
            </Button>
            <Button type="submit" form={FORM_ID} disabled={isSaving}>
              {mode === "close" ? (
                <>
                  {isSaving ? (
                    <Loader2 className="animate-spin" aria-hidden />
                  ) : (
                    <Save aria-hidden />
                  )}
                  {FINALIZE_DIALOG_COPY.submit}
                </>
              ) : isSaving ? (
                <>
                  <Loader2 className="animate-spin" aria-hidden />
                  {t("saving")}
                </>
              ) : (
                <>
                  <Save aria-hidden />
                  {mode === "create" ? t("submitCreate") : t("submitEdit")}
                </>
              )}
            </Button>
          </>
        }
      >
        <form id={FORM_ID} onSubmit={onSubmit} noValidate>
          <TimelineEventFormFields
            isInterview={isInterview}
            isOffer={isOffer}
            isDenied={isDenied}
            occurredField={
              reports && mode !== "close" ? (
                <FormField
                  control={form.control}
                  name="occurred"
                  render={({ field }) => (
                    <FormItem>
                      <span
                        id="timeline-occurred"
                        className="text-sm leading-none font-medium"
                      >
                        {tr("occurred.label")}
                        {mode === "create" ? <RequiredMark announce /> : null}
                      </span>
                      <div
                        role="group"
                        aria-labelledby="timeline-occurred"
                        aria-describedby="timeline-occurred-hint"
                        className={`${SEG_CLASS} grid-cols-2`}
                      >
                        {(["yes", "no"] as const).map((answer) => (
                          <button
                            key={answer}
                            type="button"
                            className={segItemClass(field.value === answer)}
                            aria-pressed={field.value === answer}
                            disabled={isSaving}
                            onClick={() => field.onChange(answer)}
                          >
                            {tr(`occurred.${answer}`)}
                          </button>
                        ))}
                      </div>
                      <p
                        id="timeline-occurred-hint"
                        className="text-[13px] text-muted-foreground"
                      >
                        {field.value === "yes"
                          ? tr("occurred.hintYes")
                          : field.value === "no"
                            ? tr("occurred.hintNo")
                            : tr("occurred.hintNone")}
                      </p>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              ) : null
            }
            reportHint={
              !reports || isInterview ? null : mode === "close" ? (
                <p className="rounded-[14px] bg-muted px-3.5 py-3 text-[13px] text-muted-foreground">
                  {tr("closeHint")}
                </p>
              ) : mode === "create" && (isOffer || isDenied) ? (
                <p className="rounded-[14px] bg-muted px-3.5 py-3 text-[13px] text-muted-foreground">
                  {tr("outcomeHint")}
                </p>
              ) : null
            }
            typeField={
              <FormField
                control={form.control}
                name="event_type"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      {mode === "close"
                        ? FINALIZE_DIALOG_COPY.outcomeLabel
                        : t("eventType")}
                    </FormLabel>
                    <FormControl>
                      <EventTypeSelector
                        value={field.value}
                        onValueChange={field.onChange}
                        options={
                          mode === "close" ? CLOSE_TYPE_OPTIONS : undefined
                        }
                        showHint={mode === "close"}
                        label={
                          mode === "close"
                            ? FINALIZE_DIALOG_COPY.outcomeLabel
                            : undefined
                        }
                        disabled={isSaving}
                        aria-invalid={Boolean(form.formState.errors.event_type)}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            interviewTypeField={
              <FormField
                control={form.control}
                name="interview_type"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("interviewType")}</FormLabel>
                    <FormControl>
                      <InterviewTypeSelect
                        value={
                          (field.value as InterviewType) ||
                          DEFAULT_INTERVIEW_TYPE
                        }
                        current={
                          event?.type === "interview"
                            ? event.interviewType
                            : null
                        }
                        onValueChange={field.onChange}
                        disabledValues={interviewTypeDisabledValues}
                        disabled={isSaving}
                        aria-invalid={Boolean(
                          form.formState.errors.interview_type,
                        )}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            deniedReasonField={
              <FormField
                control={form.control}
                name="denied_reason"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{TIMELINE_COPY.deniedReasonLabel}</FormLabel>
                    <FormControl>
                      <DeniedReasonSelect
                        value={
                          (field.value as DeniedReason) || DEFAULT_DENIED_REASON
                        }
                        onValueChange={field.onChange}
                        disabled={isSaving}
                        aria-invalid={Boolean(
                          form.formState.errors.denied_reason,
                        )}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            eventDateField={
              isNone ? null : (
                <FormField
                  control={form.control}
                  name="event_date"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>{t("date")}</FormLabel>
                      <FormControl>
                        <DatePickerInput
                          value={field.value}
                          onChange={(date) => field.onChange(date ?? "")}
                          maxDate={closesWithEvent ? new Date() : undefined}
                          disabled={isSaving}
                          aria-invalid={Boolean(
                            form.formState.errors.event_date,
                          )}
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              )
            }
            startTimeField={
              <FormField
                control={form.control}
                name="start_time"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("start")}</FormLabel>
                    <FormControl>
                      <Input type="time" disabled={isSaving} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            endTimeField={
              <FormField
                control={form.control}
                name="end_time"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("end")}</FormLabel>
                    <FormControl>
                      <Input type="time" disabled={isSaving} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            timezoneField={
              <FormField
                control={form.control}
                name="timezone"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{TIMEZONE_COPY.label}</FormLabel>
                    <FormControl>
                      <TimezoneSelect
                        value={field.value}
                        onValueChange={field.onChange}
                        disabled={isSaving}
                        aria-invalid={Boolean(form.formState.errors.timezone)}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            salaryPeriodField={
              <FormField
                control={form.control}
                name="salary_period"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("salaryPeriod")}</FormLabel>
                    <FormControl>
                      <SalaryPeriodToggle
                        value={(field.value as OfferSalaryPeriod | "") ?? ""}
                        onValueChange={field.onChange}
                        disabled={isSaving}
                        aria-invalid={Boolean(
                          form.formState.errors.salary_period,
                        )}
                      />
                    </FormControl>
                    {isLegacyHourlyOffer ? (
                      <FormDescription>
                        {TIMELINE_COPY.legacyHourlyOffer}
                      </FormDescription>
                    ) : null}
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            salaryAmountField={
              <FormField
                control={form.control}
                name="salary_amount"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("amount")}</FormLabel>
                    <FormControl>
                      <Input
                        type="number"
                        inputMode="decimal"
                        min={0}
                        placeholder="160000"
                        disabled={isSaving}
                        {...field}
                        value={field.value ?? ""}
                      />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            salaryCurrencyField={
              <FormField
                control={form.control}
                name="salary_currency"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>{t("currency")}</FormLabel>
                    <Select
                      value={field.value ?? ""}
                      onValueChange={field.onChange}
                      disabled={isSaving}
                    >
                      <FormControl>
                        <SelectTrigger className="w-full">
                          <SelectValue placeholder={t("currencyPlaceholder")} />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {CURRENCY_OPTIONS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
            }
            observationField={
              isNone ? null : (
                <FormField
                  control={form.control}
                  name="observation"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>{t("notes")}</FormLabel>
                      <FormControl>
                        <Textarea
                          rows={3}
                          placeholder={t("notesPlaceholder")}
                          disabled={isSaving}
                          {...field}
                        />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              )
            }
          />
        </form>
      </TimelineEventDialog>
    </Form>
  );
}
