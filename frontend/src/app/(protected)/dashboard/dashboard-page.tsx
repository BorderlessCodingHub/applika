"use client";

import { useTranslations } from "next-intl";
import { StatCards } from "@/components/dashboard/stat-cards";
import { ApplicationTrendChart } from "@/components/dashboard/application-trend-chart";
import { StepConversionChart } from "@/components/dashboard/step-conversion-chart";
import { AvgDaysPerStepChart } from "@/components/dashboard/avg-days-per-step-chart";
import { PlatformBreakdown } from "@/components/dashboard/platform-breakdown";
import { ActiveVsPassiveChart } from "@/components/dashboard/active-vs-passive-chart";
import { FunnelPanel } from "@/components/dashboard/funnel-panel";
import { TopCompaniesCard } from "@/components/company/top-companies-card";
import { PlatformsCard } from "@/components/insights/platforms-card";
import { useCycleContext } from "@/contexts/cycle-context";
import { TodayScreen } from "@/components/phone/screens/today-screen";
import { useIsPhone } from "@/hooks/use-is-phone";

/**
 * `/dashboard`: below md the Today board (PRD 0021); at md and up the
 * dashboard. Both carry the Funnel and the Job platforms card since the
 * owner, 2026-12-09: "move funnel insigts to dashboard as a new panel and
 * remove the page", and the Companies card (three of the ten companies with
 * most applications, the way into `/companies`).
 */
export function DashboardPage() {
  const isPhone = useIsPhone();
  return isPhone ? <TodayScreen /> : <DashboardDesktopPage />;
}

function DashboardDesktopPage() {
  const { selectedCycleId, isViewingPastCycle } = useCycleContext();
  const t = useTranslations("dashboard");

  return (
    <div className="space-y-3">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight-display text-foreground">
          {t("title")}
        </h1>
        <p className="mt-0.5 text-base text-muted-foreground">
          {isViewingPastCycle ? t("subtitlePast") : t("subtitle")}
        </p>
      </div>

      <StatCards cycleId={selectedCycleId} />

      <ApplicationTrendChart cycleId={selectedCycleId} />

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <StepConversionChart cycleId={selectedCycleId} />
        <AvgDaysPerStepChart cycleId={selectedCycleId} />
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <PlatformBreakdown cycleId={selectedCycleId} />
        <ActiveVsPassiveChart cycleId={selectedCycleId} />
      </div>

      {/*
        The Funnel and the Companies card share a row in halves, as the rows
        above; the wide Job platforms card wraps under them, and joins them
        only where all three fit. A card that draws nothing (Job platforms
        without `platform_insights`, Companies with no company to show)
        leaves its row to the others.
      */}
      <div className="flex flex-wrap gap-3">
        <FunnelPanel cycleId={selectedCycleId} className="flex-[1_1_300px]" />
        <TopCompaniesCard layout="desktop" className="flex-[1_1_300px]" />
        <PlatformsCard
          layout="desktop"
          className="flex-[999_1_520px] rounded-xl border bg-card p-5 shadow-sm"
        />
      </div>
    </div>
  );
}
