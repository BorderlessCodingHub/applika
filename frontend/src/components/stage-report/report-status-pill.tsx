"use client";

import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";
import type { ReportStatus } from "@/services/types/timeline";

const PILL_CLASS: Record<ReportStatus, string> = {
  not_yet: "bg-muted text-foreground",
  pending: "bg-warning/20 text-foreground",
  skipped: "bg-muted text-muted-foreground",
  reported: "bg-primary-muted text-accent-foreground",
};

/**
 * A stage's report status (R-013, board AppTimeline): Scheduled (logged Not
 * yet), Report pending, Skipped, Reported. Nothing for a stage never asked.
 */
export function ReportStatusPill({
  status,
  className,
}: {
  status: ReportStatus | null | undefined;
  className?: string;
}) {
  const t = useTranslations("stageReport");
  if (!status) return null;
  return (
    <span
      data-slot="report-status"
      data-status={status}
      className={cn(
        "inline-flex h-[22px] shrink-0 items-center rounded-full px-2 text-[11px] font-semibold whitespace-nowrap",
        PILL_CLASS[status],
        className,
      )}
    >
      <span className="sr-only">
        {t("statusLabel", { status: t(`status.${status}`) })}
      </span>
      <span aria-hidden="true">{t(`status.${status}`)}</span>
    </span>
  );
}
