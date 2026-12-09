"use client";

import { useId } from "react";
import { useTranslations } from "next-intl";

import {
  FlaggedReportCard,
  canResolve,
} from "@/components/admin/flagged-report-card";
import { PhoneConfirmSheet } from "@/components/phone/phone-confirm-sheet";
import {
  PhoneLoadable,
  PhoneSkeleton,
  PhoneSkeletonCard,
  type PhoneLoad,
} from "@/components/phone/phone-load";
import { PhoneSegmented } from "@/components/phone/phone-segmented";
import {
  PhoneAlertCard,
  PhoneEmptyCard,
} from "@/components/phone/phone-state-card";
import type {
  FlaggedReport,
  FlaggedReportsStatus,
} from "@/services/types/admin";

export const FLAGGED_STATUSES: readonly FlaggedReportsStatus[] = [
  "open",
  "hidden",
  "all",
];

export interface AdminFlaggedReportsViewProps {
  status: FlaggedReportsStatus;
  onStatusChange: (status: FlaggedReportsStatus) => void;
  reports: PhoneLoad<readonly FlaggedReport[]>;
  /** The report a Restore or Remove is running on. */
  pending: string | null;
  onRestore: (report: FlaggedReport) => void;
  /** Asks first: `confirming` is the report the sheet asks about. */
  onAskRemove: (report: FlaggedReport) => void;
  confirming: FlaggedReport | null;
  onConfirmRemove: () => void;
  onCancelRemove: () => void;
  /** What the last action did, or why it was refused: said once, here. */
  notice: { tone: "status" | "alert"; text: string } | null;
}

/**
 * Admin "Flagged reports" below md (R-020; no board, V2 patterns: the
 * admin header's chips over it, a segmented filter, one card per report,
 * the confirm sheet before Remove, a refusal said once in place). Admin
 * only, not gated.
 */
export function AdminFlaggedReportsScreenView({
  status,
  onStatusChange,
  reports,
  pending,
  onRestore,
  onAskRemove,
  confirming,
  onConfirmRemove,
  onCancelRemove,
  notice,
}: AdminFlaggedReportsViewProps) {
  const t = useTranslations("admin.flaggedReports");
  const tCommon = useTranslations("common");
  const filterId = useId();

  return (
    <div
      data-slot="phone-admin-flagged-reports"
      data-status={status}
      className="ph-app flex flex-col gap-4 px-5 pt-2 pb-10"
    >
      <span id={filterId} className="ph-sr">
        {t("filterLabel")}
      </span>
      <PhoneSegmented<FlaggedReportsStatus>
        labelledBy={filterId}
        value={status}
        onValueChange={onStatusChange}
        segments={FLAGGED_STATUSES.map((value) => ({
          value,
          label: t(`filter.${value}`),
        }))}
      />
      {notice ? (
        <p
          role={notice.tone}
          data-slot="flagged-notice"
          className="ph-hint text-foreground"
        >
          {notice.text}
        </p>
      ) : null}
      <PhoneLoadable
        state={reports}
        loading={
          <PhoneSkeleton label={t("loading")}>
            <PhoneSkeletonCard className="h-[220px]" />
            <PhoneSkeletonCard className="h-[220px]" />
          </PhoneSkeleton>
        }
        error={(failure) => (
          <PhoneAlertCard
            title={t("loadError")}
            body={failure.message}
            retryLabel={t("retry")}
            onRetry={failure.onRetry}
            retrying={failure.retrying}
          />
        )}
      >
        {(rows) =>
          rows.length === 0 ? (
            <PhoneEmptyCard
              data-slot="flagged-empty"
              title={t(`empty.${status}`)}
            />
          ) : (
            <div className="flex flex-col gap-3.5">
              <p className="ph-hint">{t("count", { count: rows.length })}</p>
              {rows.map((report) => (
                <FlaggedReportCard
                  key={report.public_id}
                  report={report}
                  actions={
                    canResolve(report) ? (
                      <div className="flex gap-2">
                        <button
                          type="button"
                          data-action="restore-report"
                          aria-disabled={
                            pending === report.public_id || undefined
                          }
                          onClick={() => {
                            if (!pending) onRestore(report);
                          }}
                          className="ph-btn ph-sec ph-sm flex-1"
                        >
                          {t("restore")}
                        </button>
                        <button
                          type="button"
                          data-action="remove-report"
                          aria-disabled={
                            pending === report.public_id || undefined
                          }
                          onClick={() => {
                            if (!pending) onAskRemove(report);
                          }}
                          className="ph-btn ph-sec ph-sm flex-1 text-[var(--destructive-text)]"
                        >
                          {t("remove")}
                        </button>
                      </div>
                    ) : null
                  }
                />
              ))}
            </div>
          )
        }
      </PhoneLoadable>
      <PhoneConfirmSheet
        open={confirming !== null}
        onOpenChange={(open) => {
          if (!open) onCancelRemove();
        }}
        title={t("removeTitle")}
        description={t("removeBody")}
        cancelLabel={tCommon("cancel")}
        confirmLabel={t("remove")}
        tone="danger"
        pending={confirming !== null && pending === confirming.public_id}
        onConfirm={onConfirmRemove}
        confirmAction="confirm-remove-report"
      />
    </div>
  );
}
