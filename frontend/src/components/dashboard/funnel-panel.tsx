"use client";

import { useId } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useGeneralStats, useStepConversion } from "@/hooks/use-statistics";
import { useFormatNumber } from "@/i18n/format-number";
import { errorWords } from "@/lib/api-error-message";
import { FUNNEL_STAGES, funnel, type FunnelRow } from "@/lib/funnel";
import { cn } from "@/lib/utils";

export interface FunnelPanelViewProps {
  /** `null` while loading. */
  rows: readonly FunnelRow[] | null;
  error?: { message: string; onRetry: () => void } | null;
  className?: string;
}

/**
 * The dashboard's Funnel panel at md and up: Applied, Screening, Technical
 * and Offer, each a count and a whole percent of Applied with its bar. The
 * owner, 2026-12-09: "move funnel insigts to dashboard as a new panel and
 * remove the page". Props in, the panel out.
 */
export function FunnelPanelView({
  rows,
  error,
  className,
}: FunnelPanelViewProps) {
  const t = useTranslations("dashboard.funnel");
  const tStage = useTranslations("phone.pipeline.stage");
  const formatNumber = useFormatNumber();
  const titleId = useId();

  return (
    <Card
      role="region"
      aria-labelledby={titleId}
      data-slot="dashboard-funnel"
      className={cn("animate-fade-in-up gap-0 p-5", className)}
    >
      <div className="pb-4">
        <h2 id={titleId} className="text-base">
          {t("title")}
        </h2>
        <p className="text-xs text-muted-foreground">{t("description")}</p>
      </div>
      {error ? (
        <div role="alert" className="flex flex-col items-start gap-2">
          <p className="text-[13px] text-muted-foreground">{error.message}</p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={error.onRetry}
          >
            {t("retry")}
          </Button>
        </div>
      ) : rows === null ? (
        <Skeleton className="h-[176px] w-full rounded-lg" />
      ) : (
        <div className="flex flex-col gap-3">
          {FUNNEL_STAGES.map((stage) => {
            const row = rows.find((r) => r.stage === stage) ?? {
              stage,
              count: 0,
              percent: 0,
            };
            return (
              <div key={stage} data-stage={stage}>
                <div className="flex items-baseline justify-between gap-2 text-sm">
                  <span className="font-medium">{tStage(stage)}</span>
                  <span>
                    <span className="font-numeric font-semibold">
                      {formatNumber(row.count)}
                    </span>{" "}
                    <span className="font-numeric text-muted-foreground">
                      {formatNumber(row.percent)}%
                    </span>
                  </span>
                </div>
                <div
                  aria-hidden="true"
                  className="mt-1.5 h-2 overflow-hidden rounded-full bg-muted"
                >
                  <div
                    className="h-full rounded-full bg-primary"
                    style={{ width: `${Math.max(row.percent, 3)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

/** The Funnel panel on the cycle the dashboard shows. */
export function FunnelPanel({
  cycleId,
  className,
}: {
  cycleId?: string | null;
  className?: string;
}) {
  const general = useGeneralStats(cycleId);
  const conversion = useStepConversion(cycleId);
  const failed = general.isError
    ? general
    : conversion.isError
      ? conversion
      : null;

  return (
    <FunnelPanelView
      className={className}
      rows={
        general.data && conversion.data
          ? funnel(general.data, conversion.data)
          : null
      }
      error={
        failed
          ? {
              message: errorWords(failed.error),
              onRetry: () => {
                if (general.isError) void general.refetch();
                if (conversion.isError) void conversion.refetch();
              },
            }
          : null
      }
    />
  );
}
