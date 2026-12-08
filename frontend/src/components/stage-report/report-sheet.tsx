"use client";

import { isAxiosError } from "axios";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState, type ReactNode } from "react";
import { Check, Loader2 } from "lucide-react";
import { toast } from "sonner";

import {
  PhoneSheetDescription,
  PhoneSheetFrame,
  PhoneSheetTitle,
} from "@/components/phone/phone-sheet";
import { DifficultyScale } from "@/components/stage-report/difficulty-scale";
import { RequiredMark } from "@/components/stage-report/required-mark";
import {
  DENIED_FEEDBACK,
  DENIED_HOW,
  MAX_NOTES,
  NEGOTIATION,
  OFFER_HOW,
  OTHER_STAGE,
  initialReportForm,
  initialStage,
  isReportReady,
  missingFields,
  reportKind,
  stageRows,
  toStageReportPayload,
  type ReportFormState,
} from "@/components/stage-report/report-form";
import {
  INPUT_CLASS,
  LABEL_CLASS,
  SEG_CLASS,
  chipClass,
  segItemClass,
} from "@/components/stage-report/report-ui";
import { StageChips } from "@/components/stage-report/stage-chips";
import { TopicPicker } from "@/components/stage-report/topic-picker";
import { formatEventDate } from "@/components/timeline/timeline-format";
import type { TimelineEventView } from "@/components/timeline/timeline-types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useInterviewTypeCatalog,
  useReportStageTypes,
} from "@/hooks/use-interview-types";
import { useIsPhone } from "@/hooks/use-is-phone";
import { usePutStageReport } from "@/hooks/use-put-stage-report";
import { type Locale } from "@/i18n/config";
import { getApiError } from "@/lib/api-client";
import {
  interviewTypeName,
  interviewTypeRow,
} from "@/lib/interview-type-label";
import { cn } from "@/lib/utils";
import type { OwnReport, ReportStageTypeRow } from "@/services/types/timeline";

/**
 * Why the sheet asks: the last stage before an update or a close (step 1),
 * the event just logged (the last step), or a stage reported later from the
 * application screen.
 */
export type ReportSheetContext =
  | "beforeUpdate"
  | "beforeClose"
  | "thisUpdate"
  | "later";

export interface ReportSheetProps {
  open: boolean;
  /**
   * `false` on Esc or a tap on the scrim: answers nothing (R-008). No sheet
   * in the app follows a swipe, so neither does this one.
   */
  onOpenChange: (open: boolean) => void;
  applicationId: string;
  /** The stage asked about. */
  event: TimelineEventView;
  context: ReportSheetContext;
  /** Where the sheet sits in the log-update flow ("Step 1 of 3"). */
  step?: { index: number; total: number };
  /** The company, for the line under the title. */
  companyName?: string | null;
  /**
   * The report was shared, changed or skipped. Given, the caller decides
   * what shows next; absent, the sheet closes.
   */
  onAnswered?: (report: OwnReport) => void;
}

/**
 * The stage report sheet (ADR-0029, R-006..R-011; boards Main/DeskReport,
 * ReportSkipped, DeniedReport, OfferReport, ClosePending, ReportOther,
 * OtherPick, OtherNamed). It looks required: every field carries a mark,
 * there is no close button, and "Share report" stays off, with a hint
 * naming what is missing, until every marked field is filled. One "Skip
 * this report" box right after the notes dims the fields and turns the
 * button into "Continue". Esc or the scrim answer nothing.
 *
 * A bottom sheet below md, a 600px dialog at md and up, one body.
 */
export function ReportSheet(props: ReportSheetProps) {
  const isPhone = useIsPhone();
  if (!props.open) return null;
  return isPhone ? (
    <PhoneSheetFrame
      open
      onOpenChange={props.onOpenChange}
      described
      className="max-h-[92%] pb-0"
    >
      <span className="ph-grab" aria-hidden="true" />
      <ReportSheetBody key={props.event.id} {...props} phone />
    </PhoneSheetFrame>
  ) : (
    <Dialog open onOpenChange={props.onOpenChange}>
      <DialogContent
        showCloseButton={false}
        data-slot="report-dialog"
        className="flex max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] flex-col gap-0 p-0 sm:max-w-[600px]"
      >
        <ReportSheetBody key={props.event.id} {...props} phone={false} />
      </DialogContent>
    </Dialog>
  );
}

function stageName(row: ReportStageTypeRow, locale: Locale): string {
  return locale === "pt-BR" ? row.name_pt_br : row.name_en;
}

function ReportSheetBody({
  applicationId,
  event,
  context,
  step,
  companyName,
  onAnswered,
  onOpenChange,
  phone,
}: ReportSheetProps & { phone: boolean }) {
  const t = useTranslations("stageReport");
  const locale = useLocale() as Locale;
  useInterviewTypeCatalog();
  const kind = reportKind(event);
  const isInterview = kind === "interview";
  const stages = useReportStageTypes(isInterview);
  const rows = stageRows(stages.data ?? [], event.report);
  const prefill =
    interviewTypeRow(event.interviewType)?.report_stage_type ?? OTHER_STAGE;
  const [draft, setForm] = useState<ReportFormState>(() =>
    initialReportForm(prefill, rows, event.report),
  );
  // Until the user touches the stage group (a stage chip, the Stage name or
  // the topics), the stage follows the pre-fill: the interview type catalog
  // or the stage list may land after the sheet opens. A stage it moves to
  // starts with no topics, as a picked one does.
  const [stagePicked, setStagePicked] = useState(false);
  const derivedStage = initialStage(prefill, rows, event.report);
  const form: ReportFormState =
    stagePicked || derivedStage === draft.stageType
      ? draft
      : { ...draft, stageType: derivedStage, topics: [] };
  const put = usePutStageReport();
  const notesId = useId();
  const skipId = useId();
  const set = (patch: Partial<ReportFormState>) =>
    setForm((current) => ({ ...current, ...patch }));
  // A touch in the stage group keeps the stage the user sees from then on.
  const setStageGroup = (patch: Partial<ReportFormState>) => {
    if (stagePicked) {
      set(patch);
      return;
    }
    setStagePicked(true);
    set({ stageType: form.stageType, topics: form.topics, ...patch });
  };

  const ready = isReportReady(kind, form);
  const missing = missingFields(kind, form);
  const busy = put.isPending;

  const typeKey = event.interviewType ?? "unknown";
  const typeName = interviewTypeName(typeKey, locale);
  const title = !isInterview
    ? t("title.outcome")
    : typeKey === "unknown"
      ? t("title.interviewUnknown")
      : t("title.interview", { stage: typeName.toLocaleLowerCase(locale) });
  const date = formatEventDate(event.eventDate) ?? event.eventDate;
  const where = isInterview
    ? (companyName ?? t("kind.interview"))
    : t(`kind.${kind}`);
  const sub =
    kind === "offer"
      ? t("sub.offer", { context: where, date })
      : context === "beforeClose"
        ? t("sub.stillDue", { context: where, date })
        : t("sub.shared", { context: where, date });
  const eyebrow = step
    ? t(
        context === "beforeUpdate"
          ? "eyebrow.beforeUpdate"
          : context === "beforeClose"
            ? "eyebrow.beforeClose"
            : isInterview
              ? "eyebrow.thisUpdate"
              : "eyebrow.outcome",
        step,
      )
    : t("eyebrow.later");
  const skipHint =
    context === "beforeClose"
      ? t("skipHint.close")
      : kind === "offer"
        ? t("skipHint.offer")
        : kind === "denied"
          ? t("skipHint.denied")
          : t("skipHint.stage");
  const hint = !ready
    ? missing.length === 1 && missing[0] === "stageName"
      ? t("missing.otherName")
      : t("missing.list", {
          fields: missing.map((field) => t(`missing.${field}`)).join(", "),
        })
    : null;

  const submit = async () => {
    if (!ready || busy) return;
    try {
      const report = await put.mutateAsync({
        applicationId,
        eventId: event.id,
        payload: toStageReportPayload(kind, form),
      });
      toast.success(report.skipped ? t("toasts.skipped") : t("toasts.shared"));
      // The caller moves on (the next step, or closes); alone, it closes.
      if (onAnswered) onAnswered(report);
      else onOpenChange(false);
    } catch (error) {
      toast.error(
        isAxiosError(error) ? getApiError(error) : t("toasts.failed"),
      );
    }
  };

  const Title = phone ? PhoneSheetTitle : DialogTitle;
  const Description = phone ? PhoneSheetDescription : DialogDescription;

  const choices = (
    label: string,
    id: string,
    options: readonly string[],
    value: string,
    onPick: (value: string) => void,
    words: (option: string) => string,
    seg: boolean,
  ): ReactNode => (
    <div>
      <span className={LABEL_CLASS} id={id}>
        {label}
        <RequiredMark announce />
      </span>
      <div
        role="group"
        aria-labelledby={id}
        className={seg ? SEG_CLASS : "flex flex-wrap gap-2"}
        style={
          seg
            ? {
                gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))`,
              }
            : undefined
        }
      >
        {options.map((option) => (
          <button
            key={option}
            type="button"
            className={
              seg ? segItemClass(value === option) : chipClass(value === option)
            }
            aria-pressed={value === option}
            disabled={form.skip || busy}
            onClick={() => onPick(option)}
          >
            {words(option)}
          </button>
        ))}
      </div>
    </div>
  );

  return (
    <>
      <div
        className={cn(
          "flex min-h-0 flex-1 flex-col gap-[18px] overflow-y-auto overscroll-contain pb-4",
          phone ? "" : "px-7 pt-6",
        )}
      >
        <div>
          <p className="text-xs font-semibold tracking-[0.06em] text-accent-foreground uppercase">
            {eyebrow}
          </p>
          <Title className="mt-1 text-xl font-bold tracking-[-0.01em]">
            {title}
          </Title>
          <Description className="mt-1 text-[13px] leading-[1.45] text-muted-foreground">
            {sub}
          </Description>
        </div>

        <fieldset
          disabled={form.skip || busy}
          data-slot="report-fields"
          className={cn(
            "m-0 flex min-w-0 flex-col gap-[18px] border-0 p-0",
            form.skip && "opacity-35",
          )}
        >
          {isInterview ? (
            <>
              <StageChips
                stages={rows}
                value={form.stageType}
                onChange={(stageType) =>
                  setStageGroup({ stageType, topics: [] })
                }
                prefill={prefill}
                prefillTypeName={typeName}
                stageName={form.stageName}
                onStageNameChange={(name) => setStageGroup({ stageName: name })}
                nameOf={(row) => stageName(row, locale)}
                disabled={form.skip || busy}
              />
              <TopicPicker
                suggestions={(
                  rows.find((row) => row.key === form.stageType)?.topics ?? []
                ).map((topic) =>
                  locale === "pt-BR" ? topic.label_pt_br : topic.label_en,
                )}
                extra={form.extraTopics}
                value={form.topics}
                onChange={(topics, extraTopics) =>
                  setStageGroup({ topics, extraTopics })
                }
                disabled={form.skip || busy}
              />
            </>
          ) : (
            <>
              {choices(
                kind === "offer" ? t("offerHow") : t("deniedHow"),
                "report-how",
                kind === "offer" ? OFFER_HOW : DENIED_HOW,
                form.how,
                (how) => set({ how }),
                (option) => t(`how.${option}`),
                false,
              )}
              {kind === "offer"
                ? choices(
                    t("negotiation"),
                    "report-negotiation",
                    NEGOTIATION,
                    form.negotiation,
                    (negotiation) => set({ negotiation }),
                    (option) => t(`negotiationOption.${option}`),
                    true,
                  )
                : choices(
                    t("feedback"),
                    "report-feedback",
                    DENIED_FEEDBACK,
                    form.feedback,
                    (feedback) => set({ feedback }),
                    (option) => t(`feedbackOption.${option}`),
                    true,
                  )}
            </>
          )}
          <DifficultyScale
            value={form.difficulty}
            onChange={(difficulty) => set({ difficulty })}
            label={isInterview ? t("difficulty") : t("processDifficulty")}
            disabled={form.skip || busy}
          />
          <div>
            <label className={LABEL_CLASS} htmlFor={notesId}>
              {t("notes")}
              <RequiredMark />
            </label>
            <textarea
              id={notesId}
              className={cn(
                INPUT_CLASS,
                "block h-[88px] resize-none py-3 leading-[1.45]",
              )}
              aria-required="true"
              maxLength={MAX_NOTES}
              placeholder={t(`notesPlaceholder.${kind}`)}
              value={form.notes}
              onChange={(change) =>
                set({ notes: change.target.value.slice(0, MAX_NOTES) })
              }
            />
          </div>
        </fieldset>

        <label
          htmlFor={skipId}
          data-slot="report-skip"
          className={cn(
            "-mt-2 flex cursor-pointer items-start gap-3 rounded-[14px] border px-3.5 py-3",
            form.skip
              ? "border-solid border-primary bg-primary-muted"
              : "border-dashed border-border-strong",
          )}
        >
          <input
            id={skipId}
            type="checkbox"
            className="peer sr-only"
            checked={form.skip}
            disabled={busy}
            onChange={() => set({ skip: !form.skip })}
          />
          <span
            aria-hidden="true"
            className={cn(
              "flex size-[22px] flex-none items-center justify-center rounded-[7px] border-2 text-primary-foreground peer-focus-visible:outline-2 peer-focus-visible:outline-primary",
              form.skip ? "border-primary bg-primary" : "border-border-strong",
            )}
          >
            {form.skip ? <Check className="size-3.5" strokeWidth={3} /> : null}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-[15px] font-semibold">{t("skip")}</span>
            <span className="block text-[13px] leading-[1.45] text-muted-foreground">
              {skipHint}
            </span>
          </span>
        </label>
      </div>

      <div
        className={cn(
          "flex flex-none border-t border-border",
          phone
            ? "-mx-5 flex-col gap-2 px-5 pt-2.5 pb-[calc(28px+env(safe-area-inset-bottom))]"
            : "flex-row items-center gap-4 px-7 pt-4 pb-5",
        )}
      >
        {hint ? (
          <p
            role="status"
            className={cn(
              "text-[13px] leading-[1.45] text-muted-foreground",
              phone ? "text-center" : "flex-1",
            )}
          >
            {hint}
          </p>
        ) : phone ? null : (
          <span className="flex-1" />
        )}
        <button
          type="button"
          data-action="share-report"
          aria-disabled={!ready || busy}
          onClick={() => void submit()}
          className={cn(
            "flex h-[52px] cursor-pointer items-center justify-center gap-2 rounded-2xl border-0 bg-primary px-5 text-[15px] font-semibold text-primary-foreground",
            phone ? "w-full" : "min-w-40",
            (!ready || busy) && "cursor-not-allowed opacity-40",
          )}
        >
          {busy ? (
            <Loader2 aria-hidden className="size-4 animate-spin" />
          ) : null}
          {busy ? t("saving") : form.skip ? t("continue") : t("share")}
        </button>
      </div>
    </>
  );
}
