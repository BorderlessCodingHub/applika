"use client";

import { useTranslations } from "next-intl";
import { Plus } from "lucide-react";

import { ReportStatusPill } from "@/components/stage-report/report-status-pill";
import { cn } from "@/lib/utils";
import type { ReportStatus } from "@/services/types/timeline";

/**
 * A stage's report on the application screen (R-013, boards AppTimeline
 * and DeskApp): its status pill and what can be done. Scheduled: "Not yet
 * happened · we'll ask on your next update"; Report pending: "Add report";
 * Skipped: "Report it after all"; Reported: "View or edit your report".
 * A stage never asked (logged before the feature) shows no pill, and only
 * "Add report" when `canReport` (the user has the feature, PRD 0024
 * assumptions); without the feature, nothing.
 */
export function ReportStageActions({
  status,
  onReport,
  canReport = false,
  className,
}: {
  status: ReportStatus | null | undefined;
  /** Opens the stage's report sheet. */
  onReport: () => void;
  /** The user has the reports feature: a never-asked stage can be reported. */
  canReport?: boolean;
  className?: string;
}) {
  const t = useTranslations("stageReport");
  if (!status && !canReport) return null;
  return (
    <div
      data-slot="stage-report-actions"
      className={cn("flex flex-wrap items-center gap-x-3 gap-y-1.5", className)}
    >
      <ReportStatusPill status={status} />
      {status === "not_yet" ? (
        <span className="text-[13px] text-muted-foreground">
          {t("notYetHint")}
        </span>
      ) : status === "pending" || !status ? (
        <button
          type="button"
          data-action="add-report"
          onClick={onReport}
          className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-[10px] bg-primary-muted px-3 text-sm font-semibold text-accent-foreground max-md:min-h-11"
        >
          <Plus aria-hidden className="size-4" />
          {t("addReport")}
        </button>
      ) : (
        <button
          type="button"
          data-action={
            status === "skipped" ? "report-after-all" : "view-report"
          }
          onClick={onReport}
          className="inline-flex h-9 cursor-pointer items-center text-sm font-semibold text-primary hover:text-accent-foreground max-md:min-h-11"
        >
          {status === "skipped" ? t("reportAfterAll") : t("viewReport")}
        </button>
      )}
    </div>
  );
}
