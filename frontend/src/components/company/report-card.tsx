"use client";

import { Flag, MoreHorizontal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { useIntlLocale } from "@/i18n/intl-locale";
import { monthDate, reportStageName } from "@/lib/company-reports";
import { cn } from "@/lib/utils";
import type { PublishedReport } from "@/services/interfaces/i-company-service";

/** "Nov 2026": the only date a report shows (R-016). */
export function useMonthWords(): (month: string) => string {
  const intl = useIntlLocale();
  return (month) =>
    new Intl.DateTimeFormat(intl, { month: "short", year: "numeric" }).format(
      monthDate(month),
    );
}

/** The report's stage: an interview's stage, else "Offer" or "Denied". */
export function useReportStage(): (report: PublishedReport) => string {
  const tReport = useTranslations("stageReport");
  const locale = useLocale();
  return (report) =>
    reportStageName(report, locale) ?? tReport(`kind.${report.kind}`);
}

/** "Hard · 4/5", "Email · specific feedback · 2/5". */
function useReportMeta(): (report: PublishedReport) => string {
  const t = useTranslations("companyPage");
  const tReport = useTranslations("stageReport");
  return (report) => {
    const value = report.difficulty ?? 0;
    if (report.kind === "interview") {
      return t("difficultyMeta", {
        level: tReport(`difficultyLevel.${value}`),
        value,
      });
    }
    const how = report.how ? tReport(`how.${report.how}`) : "";
    const detail =
      report.kind === "denied"
        ? t("feedbackMeta", { feedback: report.feedback ?? "none" })
        : t("negotiationMeta", {
            negotiation: report.negotiation ?? "didnt_try",
          });
    return t("outcomeMeta", { how, detail, value });
  };
}

/**
 * One report on the company page (CompanyReports, DeskCompany): its stage,
 * difficulty, topics, notes and month, never its author, application, role
 * or date (R-016). ⋯ on a phone, Flag at md and up, opens the flag sheet.
 */
export function ReportCard({
  report,
  layout,
  onFlag,
}: {
  report: PublishedReport;
  layout: "phone" | "desktop";
  onFlag: (report: PublishedReport) => void;
}) {
  const t = useTranslations("companyPage");
  const stageOf = useReportStage();
  const metaOf = useReportMeta();
  const monthOf = useMonthWords();
  const desktop = layout === "desktop";
  const topics = report.topics.join(" · ");

  return (
    <article
      data-slot="company-report"
      data-report={report.public_id}
      data-kind={report.kind}
      className={cn(
        "flex flex-col gap-2.5 rounded-[20px] bg-surface shadow-card",
        desktop ? "p-5" : "p-4",
      )}
    >
      <div className="flex min-w-0 items-center gap-2">
        <span className="inline-flex h-[22px] shrink-0 items-center rounded-full bg-primary-muted px-2 text-[11px] font-semibold whitespace-nowrap text-accent-foreground">
          {stageOf(report)}
        </span>
        <span className="min-w-0 truncate text-[13px] text-muted-foreground">
          {metaOf(report)}
        </span>
        {desktop && topics ? (
          <span className="min-w-0 truncate text-[13px]">
            {"· "}
            {topics}
          </span>
        ) : null}
        <span className="flex-1" />
        <span className="shrink-0 font-numeric text-xs text-muted-foreground">
          {monthOf(report.month)}
        </span>
        {desktop ? (
          <button
            type="button"
            data-action="flag-report"
            onClick={() => onFlag(report)}
            className="flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border-0 bg-transparent px-2.5 text-[13px] font-semibold text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <Flag aria-hidden="true" className="size-3.5" />
            {t("flag")}
          </button>
        ) : (
          <button
            type="button"
            data-action="flag-report"
            aria-label={t("reportOptions")}
            aria-haspopup="dialog"
            onClick={() => onFlag(report)}
            className="-my-2 -mr-2 flex size-11 shrink-0 cursor-pointer items-center justify-center rounded-full border-0 bg-transparent text-muted-foreground"
          >
            <MoreHorizontal aria-hidden="true" className="size-[18px]" />
          </button>
        )}
      </div>
      {!desktop && topics ? (
        <p className="text-[13px] leading-[1.45] text-foreground">{topics}</p>
      ) : null}
      <p
        className={cn(
          "text-[15px] break-words whitespace-pre-line",
          desktop ? "leading-[1.55]" : "leading-normal",
        )}
      >
        {report.notes}
      </p>
    </article>
  );
}
