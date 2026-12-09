"use client";

import type { ReactNode } from "react";
import { useTranslations } from "next-intl";

import {
  useMonthWords,
  useReportMeta,
  useReportStage,
} from "@/components/company/report-card";
import { useIntlLocale } from "@/i18n/intl-locale";
import { cn } from "@/lib/utils";
import type { FlaggedReport } from "@/services/types/admin";

export type FlaggedState = "open" | "hidden" | "restored" | "removed";

/** Removed for good, hidden by flags, waiting on an open flag, or restored. */
export function flaggedState(report: FlaggedReport): FlaggedState {
  if (report.removed) return "removed";
  if (report.hidden) return "hidden";
  if (report.flags.some((flag) => flag.resolution === null)) return "open";
  return "restored";
}

/** A report with an open flag can still be restored or removed (ADM-1024 otherwise). */
export function canResolve(report: FlaggedReport): boolean {
  const state = flaggedState(report);
  return state === "open" || state === "hidden";
}

const STATE_CLASS: Record<FlaggedState, string> = {
  open: "bg-[color-mix(in_oklch,var(--warning)_18%,transparent)] text-foreground",
  hidden:
    "bg-[color-mix(in_oklch,var(--destructive)_14%,transparent)] text-foreground",
  restored: "bg-primary-muted text-accent-foreground",
  removed: "bg-muted text-muted-foreground",
};

/**
 * One flagged report as an admin reviews it (R-020; no board, V2
 * patterns): its company, stage, the meta line the company page's card
 * shows (difficulty, and how an offer or a denial came), month, topics and
 * notes, its state, and each flag's reason, details and date, never who
 * wrote or flagged it. `actions` is the row's Restore and Remove.
 */
export function FlaggedReportCard({
  report,
  actions,
  className,
}: {
  report: FlaggedReport;
  actions?: ReactNode;
  className?: string;
}) {
  const t = useTranslations("admin.flaggedReports");
  const tFlag = useTranslations("flagReport");
  const stageOf = useReportStage();
  const metaOf = useReportMeta();
  const monthOf = useMonthWords();
  const intl = useIntlLocale();
  const state = flaggedState(report);
  const day = (iso: string) =>
    new Intl.DateTimeFormat(intl, { dateStyle: "medium" }).format(
      new Date(iso),
    );

  return (
    <article
      data-slot="flagged-report"
      data-report={report.public_id}
      data-state={state}
      className={cn(
        "flex flex-col gap-3 rounded-[20px] bg-surface p-4 shadow-card",
        className,
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 truncate text-[15px] font-semibold">
          {report.company?.name ?? t("noCompany")}
        </span>
        <span className="flex-1" />
        <span
          data-slot="flagged-state"
          className={cn(
            "inline-flex h-[22px] items-center rounded-full px-2 text-[11px] font-semibold whitespace-nowrap",
            STATE_CLASS[state],
          )}
        >
          {t(`state.${state}`)}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex h-[22px] items-center rounded-full bg-primary-muted px-2 text-[11px] font-semibold whitespace-nowrap text-accent-foreground">
          {stageOf(report)}
        </span>
        {report.difficulty ? (
          <span
            data-slot="report-meta"
            className="min-w-0 text-[13px] break-words text-muted-foreground"
          >
            {metaOf(report)}
          </span>
        ) : null}
        <span className="flex-1" />
        <span className="font-numeric text-xs text-muted-foreground">
          {monthOf(report.month)}
        </span>
      </div>
      {report.topics.length > 0 ? (
        <p className="text-[13px] text-foreground">
          {report.topics.join(" · ")}
        </p>
      ) : null}
      <p className="text-[15px] leading-normal break-words whitespace-pre-line">
        {report.notes}
      </p>
      <div className="border-t border-border pt-3">
        <p className="text-[13px] font-semibold text-muted-foreground">
          {t("flags", { count: report.flags.length })}
        </p>
        <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
          {report.flags.map((flag, index) => (
            <li
              key={`${flag.created_at}-${index}`}
              data-slot="review-flag"
              data-reason={flag.reason}
              className="rounded-[14px] bg-muted px-3 py-2"
            >
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="text-sm font-semibold">
                  {tFlag(`reason.${flag.reason}`)}
                </span>
                <span className="font-numeric text-xs text-muted-foreground">
                  {day(flag.created_at)}
                </span>
                {flag.resolution ? (
                  <span className="text-xs text-muted-foreground">
                    {"· "}
                    {t(`resolution.${flag.resolution}`)}
                  </span>
                ) : null}
              </div>
              {flag.details ? (
                <p className="mt-0.5 text-[13px] break-words text-foreground">
                  {flag.details}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
      {actions}
    </article>
  );
}
