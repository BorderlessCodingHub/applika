"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { toast } from "sonner";

import {
  FlaggedReportCard,
  canResolve,
} from "@/components/admin/flagged-report-card";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { fromQuery } from "@/components/phone/phone-query-load";
import {
  AdminFlaggedReportsScreenView,
  FLAGGED_STATUSES,
} from "@/components/phone/screens/admin-flagged-reports-screen";
import { chipClass } from "@/components/stage-report/report-ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useFlaggedReports,
  useResolveFlaggedReport,
} from "@/hooks/use-flagged-reports";
import { useIsPhone } from "@/hooks/use-is-phone";
import { errorWords } from "@/lib/api-error-message";
import type {
  FlaggedReport,
  FlaggedReportsStatus,
} from "@/services/types/admin";

/**
 * `/admin/flagged-reports` (ADR-0029, R-020): the reports users flagged,
 * with their company, content, reasons and details, never their author or
 * their flaggers; Restore shows one again, Remove hides it for good. Admin
 * only (the admin layout's guard, 403 ADM-1001 on every route), not
 * beta-gated. One state for both widths; no board (V2 patterns).
 */
export function FlaggedReportsPage() {
  const t = useTranslations("admin.flaggedReports");
  const isPhone = useIsPhone();
  const [status, setStatus] = useState<FlaggedReportsStatus>("open");
  const reports = useFlaggedReports(status);
  const resolve = useResolveFlaggedReport();
  const [pending, setPending] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<FlaggedReport | null>(null);
  const [notice, setNotice] = useState<{
    tone: "status" | "alert";
    text: string;
  } | null>(null);

  const run = async (report: FlaggedReport, action: "restore" | "remove") => {
    setPending(report.public_id);
    setNotice(null);
    try {
      await resolve.mutateAsync({ publicId: report.public_id, action });
      const text = action === "restore" ? t("restored") : t("removedToast");
      if (isPhone) setNotice({ tone: "status", text });
      else toast.success(text);
    } catch (error) {
      const text = errorWords(error) || t("failed");
      if (isPhone) setNotice({ tone: "alert", text });
      else toast.error(text);
    } finally {
      setPending(null);
      setConfirming(null);
    }
  };

  const changeStatus = (next: FlaggedReportsStatus) => {
    setStatus(next);
    setNotice(null);
  };

  if (isPhone) {
    return (
      <AdminFlaggedReportsScreenView
        status={status}
        onStatusChange={changeStatus}
        reports={fromQuery(reports)}
        pending={pending}
        onRestore={(report) => void run(report, "restore")}
        onAskRemove={setConfirming}
        confirming={confirming}
        onConfirmRemove={() => {
          if (confirming) void run(confirming, "remove");
        }}
        onCancelRemove={() => setConfirming(null)}
        notice={notice}
      />
    );
  }

  return (
    <div data-slot="admin-flagged-reports" className="flex flex-col gap-5">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight-display text-foreground">
          {t("title")}
        </h1>
        <p className="mt-0.5 max-w-[70ch] text-base text-muted-foreground">
          {t("subtitle")}
        </p>
      </div>
      <div
        role="group"
        aria-label={t("filterLabel")}
        className="flex flex-wrap gap-2"
      >
        {FLAGGED_STATUSES.map((value) => (
          <button
            key={value}
            type="button"
            data-filter={value}
            aria-pressed={status === value}
            onClick={() => changeStatus(value)}
            className={chipClass(status === value)}
          >
            {t(`filter.${value}`)}
          </button>
        ))}
      </div>

      {reports.isError ? (
        <div
          role="alert"
          className="flex flex-col items-start gap-2 rounded-[20px] bg-surface p-5 shadow-card"
        >
          <p className="font-semibold">{t("loadError")}</p>
          <p className="text-sm text-muted-foreground">
            {errorWords(reports.error)}
          </p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => void reports.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      ) : !reports.data ? (
        <div
          role="status"
          aria-label={t("loading")}
          className="grid grid-cols-1 gap-4 lg:grid-cols-2"
        >
          <Skeleton className="h-56 rounded-[20px]" />
          <Skeleton className="h-56 rounded-[20px]" />
        </div>
      ) : reports.data.length === 0 ? (
        <p
          data-slot="flagged-empty"
          className="rounded-[20px] bg-surface p-6 text-center text-sm text-muted-foreground shadow-card"
        >
          {t(`empty.${status}`)}
        </p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            {t("count", { count: reports.data.length })}
          </p>
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            {reports.data.map((report) => (
              <FlaggedReportCard
                key={report.public_id}
                report={report}
                className="p-5"
                actions={
                  canResolve(report) ? (
                    <div className="flex justify-end gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        data-action="restore-report"
                        disabled={pending !== null}
                        onClick={() => void run(report, "restore")}
                      >
                        {t("restore")}
                      </Button>
                      <ConfirmDialog
                        trigger={
                          <Button
                            type="button"
                            variant="destructive"
                            data-action="remove-report"
                            disabled={pending !== null}
                          >
                            {t("remove")}
                          </Button>
                        }
                        title={t("removeTitle")}
                        description={t("removeBody")}
                        confirmLabel={t("remove")}
                        loading={pending === report.public_id}
                        onConfirm={() => void run(report, "remove")}
                      />
                    </div>
                  ) : null
                }
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
