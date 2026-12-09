"use client";

import { useId, useRef, useState, type RefObject } from "react";
import { Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import {
  PhoneSheetDescription,
  PhoneSheetFrame,
  PhoneSheetTitle,
} from "@/components/phone/phone-sheet";
import { RequiredMark } from "@/components/stage-report/required-mark";
import { INPUT_CLASS, LABEL_CLASS } from "@/components/stage-report/report-ui";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { useFlagReport } from "@/hooks/use-company-reports";
import { useIsPhone } from "@/hooks/use-is-phone";
import { errorWords } from "@/lib/api-error-message";
import { cn } from "@/lib/utils";
import type {
  FlagReason,
  PublishedReport,
} from "@/services/interfaces/i-company-service";

/** The five reasons, in the board's order (FlagSheet; R-018). */
export const FLAG_REASONS: readonly FlagReason[] = [
  "identifies",
  "abusive",
  "false",
  "other_company",
  "other",
];

/** Details are optional, at most this long (R-018). */
export const MAX_FLAG_DETAILS = 500;

export interface FlagReportSheetProps {
  companyId: string;
  /** `null`: closed. */
  report: PublishedReport | null;
  /** The report's stage and month, as its card shows them. */
  stage: string;
  month: string;
  onClose: () => void;
  /**
   * Takes focus when the sheet closes and the control that opened it is
   * gone: a sent flag drops the report's card, ⋯ or Flag with it.
   */
  fallbackFocus?: RefObject<HTMLElement | null>;
}

/**
 * "Flag this report" (FlagSheet below md, DeskFlag at md and up; R-018): one
 * of five reasons, optional details of up to 500 characters, Cancel and
 * Send flag (off until a reason is chosen). Sent, the sheet closes, the
 * report leaves the user's list at once, focus goes to `fallbackFocus` and
 * a toast thanks them. A refusal is said once, inside the sheet.
 */
export function FlagReportSheet(props: FlagReportSheetProps) {
  const isPhone = useIsPhone();
  const opener = useRef<HTMLElement | null>(null);
  if (!props.report) return null;
  const onOpenChange = (open: boolean) => {
    if (!open) props.onClose();
  };
  return isPhone ? (
    <PhoneSheetFrame
      open
      onOpenChange={onOpenChange}
      described
      fallbackFocus={props.fallbackFocus}
      className="max-h-[92%] pb-0"
    >
      <span className="ph-grab" aria-hidden="true" />
      <FlagReportBody key={props.report.public_id} {...props} phone />
    </PhoneSheetFrame>
  ) : (
    <Dialog open onOpenChange={onOpenChange}>
      <DialogContent
        showCloseButton={false}
        data-slot="flag-dialog"
        onOpenAutoFocus={() => {
          opener.current =
            document.activeElement instanceof HTMLElement
              ? document.activeElement
              : null;
        }}
        onCloseAutoFocus={(event) => {
          // No Radix trigger opened this dialog, so focus is placed here.
          // A cancel gives it back to the Flag button that opened it. A sent
          // flag took that card away, and a mouse click on Safari or Firefox
          // for macOS leaves the page itself as the opener: then the
          // reports heading takes it.
          const target = opener.current;
          opener.current = null;
          if (target && target !== document.body && target.isConnected) {
            event.preventDefault();
            target.focus();
            return;
          }
          const fallback = props.fallbackFocus?.current;
          if (!fallback) return;
          event.preventDefault();
          fallback.focus();
        }}
        className="flex max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] flex-col gap-0 p-0 sm:max-w-[600px]"
      >
        <FlagReportBody key={props.report.public_id} {...props} phone={false} />
      </DialogContent>
    </Dialog>
  );
}

function FlagReportBody({
  companyId,
  report,
  stage,
  month,
  onClose,
  phone,
}: FlagReportSheetProps & { phone: boolean }) {
  const t = useTranslations("flagReport");
  const flag = useFlagReport();
  const [reason, setReason] = useState<FlagReason | null>(null);
  const [details, setDetails] = useState("");
  const [failure, setFailure] = useState<string | null>(null);
  const legendId = useId();
  const detailsId = useId();
  const busy = flag.isPending;

  const Title = phone ? PhoneSheetTitle : DialogTitle;
  const Description = phone ? PhoneSheetDescription : DialogDescription;

  const send = async () => {
    if (!report || !reason || busy) return;
    setFailure(null);
    try {
      const trimmed = details.trim();
      await flag.mutateAsync({
        companyId,
        publicId: report.public_id,
        payload: trimmed ? { reason, details: trimmed } : { reason },
      });
      toast.success(t("sent"), { description: t("sentHint") });
      onClose();
    } catch (error) {
      setFailure(errorWords(error, t("failed")));
    }
  };

  return (
    <>
      <div
        data-slot="flag-report-body"
        className={cn(
          "flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto overscroll-contain pb-4",
          phone ? "" : "px-7 pt-6",
        )}
      >
        <div>
          <Title className="text-xl font-bold tracking-[-0.01em]">
            {t("title")}
          </Title>
          <Description className="mt-1 text-[13px] leading-[1.45] text-muted-foreground">
            {t("sub", { stage, month })}
          </Description>
        </div>

        <fieldset
          disabled={busy}
          role="radiogroup"
          aria-labelledby={legendId}
          aria-required="true"
          className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0"
        >
          <legend id={legendId} className={cn(LABEL_CLASS, "mb-2")}>
            {t("reasonLabel")}
            <RequiredMark announce />
          </legend>
          {FLAG_REASONS.map((option) => {
            const on = reason === option;
            return (
              <label
                key={option}
                data-reason={option}
                className={cn(
                  "flex min-h-[52px] cursor-pointer items-center gap-3 rounded-[14px] border px-3.5",
                  // The radio is visually hidden: its row shows the keyboard focus.
                  "has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-ring",
                  on
                    ? "border-primary bg-primary-muted"
                    : "border-border bg-background",
                )}
              >
                <input
                  type="radio"
                  name="flag-reason"
                  value={option}
                  checked={on}
                  onChange={() => setReason(option)}
                  className="sr-only"
                />
                <span
                  aria-hidden="true"
                  className={cn(
                    "box-border size-5 shrink-0 rounded-full",
                    on
                      ? "border-[6px] border-primary"
                      : "border-2 border-border-strong",
                  )}
                />
                <span className="text-[15px] font-medium">
                  {t(`reason.${option}`)}
                </span>
              </label>
            );
          })}
        </fieldset>

        <div>
          <label htmlFor={detailsId} className={LABEL_CLASS}>
            {t("details")}{" "}
            <span className="font-medium text-muted-foreground">
              {t("optional")}
            </span>
          </label>
          <textarea
            id={detailsId}
            value={details}
            maxLength={MAX_FLAG_DETAILS}
            disabled={busy}
            placeholder={t("detailsPlaceholder")}
            onChange={(event) => setDetails(event.target.value)}
            className={cn(
              INPUT_CLASS,
              "block h-[72px] resize-none py-3 leading-[1.45]",
            )}
          />
        </div>

        {failure ? (
          <p
            role="alert"
            data-slot="flag-report-error"
            className="text-[13px] text-[var(--destructive-text)]"
          >
            {failure}
          </p>
        ) : null}
      </div>

      <div
        className={cn(
          "flex flex-none gap-2 border-t border-border",
          phone
            ? "-mx-5 px-5 pt-2.5 pb-[calc(28px+env(safe-area-inset-bottom))]"
            : "items-center justify-end px-7 pt-4 pb-5",
        )}
      >
        <button
          type="button"
          data-action="cancel-flag"
          onClick={onClose}
          className="flex h-[52px] w-[120px] flex-none cursor-pointer items-center justify-center rounded-2xl border-0 bg-muted px-5 text-[15px] font-semibold text-foreground"
        >
          {t("cancel")}
        </button>
        <button
          type="button"
          data-action="send-flag"
          aria-disabled={!reason || busy}
          aria-describedby={reason ? undefined : `${legendId}-hint`}
          onClick={() => void send()}
          className={cn(
            "flex h-[52px] cursor-pointer items-center justify-center gap-2 rounded-2xl border-0 bg-primary px-5 text-[15px] font-semibold text-primary-foreground",
            phone ? "flex-1" : "min-w-40",
            (!reason || busy) && "cursor-not-allowed opacity-40",
          )}
        >
          {busy ? (
            <Loader2 aria-hidden className="size-4 animate-spin" />
          ) : null}
          {busy ? t("sending") : t("send")}
        </button>
        <span id={`${legendId}-hint`} className="sr-only">
          {t("missing")}
        </span>
      </div>
    </>
  );
}
