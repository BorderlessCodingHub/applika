"use client";

import { useId, type ReactNode } from "react";
import { useTranslations } from "next-intl";

import { PlatformsCard } from "@/components/insights/platforms-card";
import {
  INSIGHTS_FUNNEL_STAGES,
  type InsightsFunnelRow,
  type InsightsSummary,
} from "@/components/phone/screens/insights-screen";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCycleContext } from "@/contexts/cycle-context";
import { useGeneralStats, useStepConversion } from "@/hooks/use-statistics";
import { useFormatNumber } from "@/i18n/format-number";
import { errorWords } from "@/lib/api-error-message";
import { funnel as funnelRows, insightsSummary } from "@/lib/insights";
import { cn } from "@/lib/utils";

type Load<T> =
  | { status: "loading" }
  | { status: "error"; message: string; onRetry: () => void }
  | { status: "ready"; data: T };

export interface InsightsDesktopViewProps {
  /** An archived cycle is viewed: said under the title. */
  archived: boolean;
  summary: Load<InsightsSummary>;
  funnel: Load<readonly InsightsFunnelRow[]>;
}

/**
 * DeskInsights at md and up (owner 2026-12-08, "Build a desktop /insights
 * page", reversing PRD 0021 Q9): the sidebar page with h1 Insights, three
 * stat tiles (Success rate, Applications, Active) for the cycle the header
 * picks, the Job platforms card (`platform_insights` only) and the Funnel
 * card, the same rows the phone's Insights draws (`lib/insights.ts`). When
 * the cycle's stats fail, one alert with one Try again says so above the
 * tiles; the tiles and the funnel, which rest on them, show a dash.
 */
export function InsightsDesktopView({
  archived,
  summary,
  funnel,
}: InsightsDesktopViewProps) {
  const t = useTranslations("insightsDesktop");
  const tPhone = useTranslations("phone.insights");
  const tStats = useTranslations("dashboard.stats");
  const tDashboard = useTranslations("dashboard");
  const formatNumber = useFormatNumber();
  // The funnel rests on the same stats: their failure is said once.
  const statsError = summary.status === "error" ? summary : null;

  const tile = (
    slot: string,
    label: string,
    value: (data: InsightsSummary) => string,
    primary = false,
  ) => (
    <section
      data-slot={slot}
      aria-label={label}
      className="rounded-[20px] bg-surface p-5 shadow-card"
    >
      <p className="text-[13px] font-semibold text-muted-foreground">{label}</p>
      {summary.status === "ready" ? (
        <p
          className={cn(
            "mt-1.5 font-numeric text-4xl font-bold",
            primary ? "text-primary" : "text-foreground",
          )}
        >
          {value(summary.data)}
        </p>
      ) : summary.status === "loading" ? (
        <Skeleton className="mt-2 h-10 w-24 rounded-lg" />
      ) : (
        <NoValue />
      )}
    </section>
  );

  return (
    <div
      data-slot="insights-desktop"
      className="mx-auto flex max-w-[1120px] flex-col gap-6"
    >
      <div>
        <h1 className="font-display text-[32px] font-bold tracking-tight-display text-foreground">
          {t("title")}
        </h1>
        {archived ? (
          <p className="mt-0.5 text-base text-muted-foreground">
            {tDashboard("subtitlePast")}
          </p>
        ) : null}
      </div>

      {statsError ? (
        <LoadError
          message={statsError.message}
          onRetry={statsError.onRetry}
          className="mt-0 rounded-[20px] bg-surface p-5 shadow-card"
        />
      ) : null}

      <div className="grid grid-cols-3 gap-4">
        {tile(
          "insights-tile-rate",
          tPhone("successRate"),
          (data) => `${formatNumber(Math.round(data.successRate * 10) / 10)}%`,
          true,
        )}
        {tile("insights-tile-applications", t("applications"), (data) =>
          formatNumber(data.applications),
        )}
        {tile("insights-tile-active", tStats("active"), (data) =>
          formatNumber(data.active),
        )}
      </div>

      <div className="flex flex-wrap items-start gap-4">
        <PlatformsCard layout="desktop" className="flex-[999_1_520px]" />
        <FunnelCard funnel={funnel} quiet={statsError !== null} />
      </div>
    </div>
  );
}

function FunnelCard({
  funnel,
  quiet,
}: {
  funnel: Load<readonly InsightsFunnelRow[]>;
  /** The stats' failure is already said above the tiles. */
  quiet: boolean;
}) {
  const tPhone = useTranslations("phone.insights");
  const tStage = useTranslations("phone.pipeline.stage");
  const formatNumber = useFormatNumber();

  return (
    <Card
      slot="insights-funnel"
      title={tPhone("funnel")}
      sub={tPhone("funnelSub")}
      className="flex-[1_1_300px]"
    >
      {funnel.status === "ready" ? (
        <div className="mt-4 flex flex-col gap-3">
          {INSIGHTS_FUNNEL_STAGES.map((stage) => {
            const row = funnel.data.find((r) => r.stage === stage) ?? {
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
      ) : funnel.status === "loading" ? (
        <Skeleton className="mt-4 h-[176px] rounded-lg" />
      ) : quiet ? (
        <NoValue />
      ) : (
        <LoadError message={funnel.message} onRetry={funnel.onRetry} />
      )}
    </Card>
  );
}

function Card({
  slot,
  title,
  sub,
  className,
  children,
}: {
  slot: string;
  title: string;
  sub?: string;
  className?: string;
  children: ReactNode;
}) {
  const titleId = useId();
  return (
    <section
      aria-labelledby={titleId}
      data-slot={slot}
      className={cn(
        "min-w-0 rounded-[20px] bg-surface p-[22px] shadow-card",
        className,
      )}
    >
      <h2 id={titleId} className="text-lg font-bold">
        {title}
      </h2>
      {sub ? (
        <p className="mt-0.5 text-[13px] text-muted-foreground">{sub}</p>
      ) : null}
      {children}
    </section>
  );
}

/** A value the failed stats could not give: a dash, no number. */
function NoValue() {
  return (
    <p
      aria-hidden="true"
      data-slot="insights-no-value"
      className="mt-1.5 font-numeric text-4xl font-bold text-muted-foreground"
    >
      —
    </p>
  );
}

function LoadError({
  message,
  onRetry,
  className,
}: {
  message: string;
  onRetry: () => void;
  className?: string;
}) {
  const t = useTranslations("platformInsights");
  return (
    <div
      role="alert"
      data-slot="insights-load-error"
      className={cn("mt-2 flex flex-col items-start gap-2", className)}
    >
      <p className="text-[13px] text-muted-foreground">{message}</p>
      <Button type="button" variant="secondary" size="sm" onClick={onRetry}>
        {t("retry")}
      </Button>
    </div>
  );
}

function load<T>(query: {
  data: T | undefined;
  isError: boolean;
  error: unknown;
  refetch: () => unknown;
}): Load<T> {
  if (query.isError) {
    return {
      status: "error",
      message: errorWords(query.error),
      onRetry: () => void query.refetch(),
    };
  }
  if (query.data === undefined) return { status: "loading" };
  return { status: "ready", data: query.data };
}

/** DeskInsights, wired on the cycle the header picks (`CycleProvider`). */
export function InsightsDesktop() {
  const { selectedCycleId, isViewingPastCycle } = useCycleContext();
  const general = load(useGeneralStats(selectedCycleId));
  const conversion = load(useStepConversion(selectedCycleId));

  const summary: Load<InsightsSummary> =
    general.status === "ready"
      ? { status: "ready", data: insightsSummary(general.data) }
      : general;
  const funnel: Load<readonly InsightsFunnelRow[]> =
    general.status !== "ready"
      ? general
      : conversion.status !== "ready"
        ? conversion
        : {
            status: "ready",
            data: funnelRows(general.data, conversion.data),
          };

  return (
    <InsightsDesktopView
      archived={isViewingPastCycle}
      summary={summary}
      funnel={funnel}
    />
  );
}
