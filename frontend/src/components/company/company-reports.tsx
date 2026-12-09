"use client";

import { useId, useState } from "react";
import { Loader2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { FlagReportSheet } from "@/components/company/flag-report-sheet";
import {
  ReportCard,
  useMonthWords,
  useReportStage,
} from "@/components/company/report-card";
import { ReportSummary } from "@/components/company/report-summary";
import { chipClass } from "@/components/stage-report/report-ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  COMPANY_REPORTS_PAGE,
  useCompanyReports,
} from "@/hooks/use-company-reports";
import { useReportStageTypes } from "@/hooks/use-interview-types";
import { errorWords } from "@/lib/api-error-message";
import {
  OUTCOMES_FILTER,
  localName,
  stageFilters,
  type StageFilter,
} from "@/lib/company-reports";
import { cn } from "@/lib/utils";
import type {
  CompanyProfile,
  PublishedReport,
} from "@/services/interfaces/i-company-service";

type Layout = "phone" | "desktop";

/**
 * Below the floor (no board: the V2 empty-state pattern, the owner walks
 * it): the section says "Not enough reports yet" and why, and shows no
 * count, no summary and no report (R-016), for the authors too.
 */
export function NotEnoughReports({ layout }: { layout: Layout }) {
  const t = useTranslations("companyPage");
  return (
    <div
      data-slot="company-not-enough"
      className={cn(
        "flex flex-col items-center gap-1 rounded-[20px] border border-dashed border-border-strong text-center",
        layout === "desktop" ? "px-6 py-10" : "px-5 py-8",
      )}
    >
      <p className="text-base font-semibold">{t("notEnoughReports")}</p>
      <p className="max-w-[46ch] text-[13px] leading-[1.45] text-muted-foreground">
        {t("notEnoughHint")}
      </p>
    </div>
  );
}

/**
 * The company page's reports section (CompanyReports, DeskCompany;
 * R-015..R-018): the heading, then below the floor `NotEnoughReports`;
 * above it the summary, the stage and Outcomes filter, the reports newest
 * first four at a time, "No reports for this stage yet." for an empty one,
 * and the flag sheet.
 */
export function CompanyReports({
  companyId,
  profile,
  layout,
}: {
  companyId: string;
  profile: CompanyProfile;
  layout: Layout;
}) {
  const t = useTranslations("companyPage");
  const headingId = useId();
  const desktop = layout === "desktop";

  return (
    <section
      aria-labelledby={headingId}
      data-slot="company-reports"
      data-enough={profile.enough_reports}
      className="flex flex-col gap-3.5"
    >
      <div>
        <h2
          id={headingId}
          className={cn(
            "font-bold tracking-[-0.01em]",
            desktop ? "text-[22px]" : "text-xl",
          )}
        >
          {t("reports")}
        </h2>
        {profile.enough_reports ? (
          <p className="mt-0.5 text-[13px] leading-[1.45] text-muted-foreground">
            {t("reportsSub", { count: profile.report_count })}
          </p>
        ) : null}
      </div>
      {profile.enough_reports ? (
        <AboveFloor companyId={companyId} profile={profile} layout={layout} />
      ) : (
        <NotEnoughReports layout={layout} />
      )}
    </section>
  );
}

function AboveFloor({
  companyId,
  profile,
  layout,
}: {
  companyId: string;
  profile: Extract<CompanyProfile, { enough_reports: true }>;
  layout: Layout;
}) {
  const desktop = layout === "desktop";
  const summary = <ReportSummary summary={profile.summary} />;
  const list = (
    <ReportList
      companyId={companyId}
      layout={layout}
      summary={profile.summary.stages}
    />
  );

  return desktop ? (
    <div className="flex flex-wrap items-start gap-6">
      <div className="flex min-w-0 flex-[1_1_300px] flex-col gap-4">
        {summary}
      </div>
      <div className="flex min-w-0 flex-[999_1_460px] flex-col gap-3.5">
        {list}
      </div>
    </div>
  ) : (
    <>
      {summary}
      {list}
    </>
  );
}

function ReportList({
  companyId,
  layout,
  summary,
}: {
  companyId: string;
  layout: Layout;
  summary: Extract<
    CompanyProfile,
    { enough_reports: true }
  >["summary"]["stages"];
}) {
  const t = useTranslations("companyPage");
  const locale = useLocale();
  const desktop = layout === "desktop";
  const [stage, setStage] = useState<string | null>(null);
  const [flagging, setFlagging] = useState<PublishedReport | null>(null);
  const stages = useReportStageTypes();
  const reports = useCompanyReports(companyId, stage);
  const stageOf = useReportStage();
  const monthOf = useMonthWords();

  const filters = stageFilters(stages.data ?? [], summary);
  const label = (filter: StageFilter) =>
    filter.key === null
      ? t("all")
      : filter.key === OUTCOMES_FILTER
        ? t("outcomes")
        : localName(filter, locale);

  const items = reports.data?.pages.flatMap((page) => page.items) ?? [];
  const last = reports.data?.pages.at(-1);
  const total = last && last.enough_reports ? last.total : items.length;
  const more = Math.min(
    COMPANY_REPORTS_PAGE,
    Math.max(0, total - items.length),
  );

  return (
    <>
      <div
        role="group"
        aria-label={t("filterLabel")}
        data-slot="company-filters"
        className={cn(
          "flex gap-2",
          desktop
            ? "flex-wrap"
            : "-mx-5 [scrollbar-width:none] flex-nowrap overflow-x-auto px-5",
        )}
      >
        {filters.map((filter) => {
          const on = filter.key === stage;
          return (
            <button
              key={filter.key ?? "all"}
              type="button"
              data-filter={filter.key ?? "all"}
              aria-pressed={on}
              onClick={() => setStage(filter.key)}
              className={chipClass(on, "justify-center max-md:min-w-11")}
            >
              {label(filter)}
            </button>
          );
        })}
      </div>

      {reports.isError ? (
        <div
          role="alert"
          className="flex flex-col items-start gap-2 rounded-[20px] bg-surface p-4 shadow-card"
        >
          <p className="text-sm font-semibold">{t("loadError")}</p>
          <p className="text-[13px] text-muted-foreground">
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
      ) : reports.isPending ? (
        <div
          role="status"
          aria-label={t("loading")}
          className="flex flex-col gap-3"
        >
          <Skeleton className="h-28 rounded-[20px]" />
          <Skeleton className="h-28 rounded-[20px]" />
        </div>
      ) : items.length === 0 ? (
        <p
          data-slot="company-empty-stage"
          className="rounded-[20px] bg-surface p-4 text-center text-[13px] leading-[1.45] text-muted-foreground shadow-card"
        >
          {t("emptyStage")}
        </p>
      ) : (
        <div data-slot="company-report-list" className="flex flex-col gap-3.5">
          {items.map((report) => (
            <ReportCard
              key={report.public_id}
              report={report}
              layout={layout}
              onFlag={setFlagging}
            />
          ))}
        </div>
      )}

      {reports.hasNextPage && more > 0 ? (
        <button
          type="button"
          data-action="show-more-reports"
          aria-disabled={reports.isFetchingNextPage || undefined}
          onClick={() => {
            if (!reports.isFetchingNextPage) void reports.fetchNextPage();
          }}
          className={cn(
            "flex h-[52px] cursor-pointer items-center justify-center gap-2 rounded-2xl border-0 bg-muted px-5 text-[15px] font-semibold text-foreground",
            desktop ? "w-[200px] self-center" : "w-full",
          )}
        >
          {reports.isFetchingNextPage ? (
            <>
              <Loader2 aria-hidden className="size-4 animate-spin" />
              {t("loadingMore")}
            </>
          ) : (
            t("showMore", { count: more })
          )}
        </button>
      ) : null}

      <FlagReportSheet
        companyId={companyId}
        report={flagging}
        stage={flagging ? stageOf(flagging) : ""}
        month={flagging ? monthOf(flagging.month) : ""}
        onClose={() => setFlagging(null)}
      />
    </>
  );
}
