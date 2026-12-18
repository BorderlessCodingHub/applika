"use client";

import { useId, useRef, useState, type RefObject } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

import { FlagReportSheet } from "@/components/company/flag-report-sheet";
import {
  ReportCard,
  useMonthWords,
  useReportStage,
} from "@/components/company/report-card";
import { ReportSummary } from "@/components/company/report-summary";
import {
  CARD_RADIUS,
  CARD_SURFACE,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { chipClass } from "@/components/stage-report/report-ui";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  COMPANY_QUERY_KEY,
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
  CompanyReportsPage,
  PublishedReport,
} from "@/services/interfaces/i-company-service";

type Summary = Extract<CompanyProfile, { enough_reports: true }>["summary"];
type ReportsQuery = ReturnType<typeof useCompanyReports>;

/**
 * Below the floor (no board: the V2 empty-state pattern, the owner walks
 * it): the section says "Not enough reports yet" and why, the floor the
 * API applies (`min_authors`) in its words, and shows no count, no summary
 * and no report (R-016), for the authors too.
 */
export function NotEnoughReports({
  layout,
  minAuthors,
}: {
  layout: CompanyLayout;
  minAuthors: number;
}) {
  const t = useTranslations("companyPage");
  return (
    <div
      data-slot="company-not-enough"
      className={cn(
        "flex flex-col items-center gap-1 border border-dashed border-border-strong text-center",
        CARD_RADIUS[layout],
        layout === "desktop" ? "px-6 py-10" : "px-5 py-8",
      )}
    >
      <p className="text-base font-semibold">{t("notEnoughReports")}</p>
      <p className="max-w-[46ch] text-[13px] leading-[1.45] text-muted-foreground">
        {t("notEnoughHint", { count: minAuthors })}
      </p>
    </div>
  );
}

/**
 * The company page's reports section (CompanyReports, DeskCompany;
 * R-015..R-018): the heading, then below the floor `NotEnoughReports`;
 * above it the summary, the stage and Outcomes filter, the reports newest
 * first four at a time, "No reports for this stage yet." for an empty one,
 * and the flag sheet. The floor is the profile's, or the list's when it
 * says the company fell below it since (a flag hid a report): then the
 * count, the summary and the cards all leave at once (R-016, R-019).
 */
export function CompanyReports({
  companyId,
  profile,
  layout,
}: {
  companyId: string;
  profile: CompanyProfile;
  layout: CompanyLayout;
}) {
  const t = useTranslations("companyPage");
  const headingId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  const desktop = layout === "desktop";
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<string | null>(null);
  const reports = useCompanyReports(
    profile.enough_reports ? companyId : null,
    stage,
  );
  // Any page read below the floor (a later "Show more" after a flag hid a
  // report) drops the whole section, not only that page.
  const listBelow =
    reports.data?.pages.some((page) => !page.enough_reports) ?? false;
  const above = profile.enough_reports && !listBelow ? profile : null;

  const pickStage = (next: string | null) => {
    setStage(next);
    // The list of another stage is read anew: the count and the summary too.
    void queryClient.invalidateQueries({
      queryKey: COMPANY_QUERY_KEY.profile(companyId),
    });
  };

  return (
    <section
      aria-labelledby={headingId}
      data-slot="company-reports"
      data-enough={above !== null}
      className="flex flex-col gap-3.5"
    >
      <div>
        <h2
          id={headingId}
          ref={headingRef}
          tabIndex={-1}
          className={cn(
            "font-bold tracking-[-0.01em] outline-none",
            desktop ? "text-[22px]" : "text-xl",
          )}
        >
          {t("reports")}
        </h2>
        {above ? (
          <p className="mt-0.5 text-[13px] leading-[1.45] text-muted-foreground">
            {t("reportsSub", { count: above.report_count })}
          </p>
        ) : null}
      </div>
      {above ? (
        <AboveFloor
          companyId={companyId}
          summary={above.summary}
          layout={layout}
          stage={stage}
          onStageChange={pickStage}
          reports={reports}
          headingRef={headingRef}
        />
      ) : (
        <NotEnoughReports layout={layout} minAuthors={profile.min_authors} />
      )}
    </section>
  );
}

function AboveFloor({
  summary,
  layout,
  ...list
}: {
  companyId: string;
  summary: Summary;
  layout: CompanyLayout;
  stage: string | null;
  onStageChange: (stage: string | null) => void;
  reports: ReportsQuery;
  headingRef: RefObject<HTMLHeadingElement | null>;
}) {
  // At md and up the section sits in the page's wide column, beside the
  // company's own numbers: the summary stacks above the list there too.
  return (
    <>
      <ReportSummary summary={summary} layout={layout} />
      <ReportList {...list} layout={layout} summary={summary.stages} />
    </>
  );
}

function ReportList({
  companyId,
  layout,
  summary,
  stage,
  onStageChange,
  reports,
  headingRef,
}: {
  companyId: string;
  layout: CompanyLayout;
  summary: Summary["stages"];
  stage: string | null;
  onStageChange: (stage: string | null) => void;
  reports: ReportsQuery;
  headingRef: RefObject<HTMLHeadingElement | null>;
}) {
  const t = useTranslations("companyPage");
  const locale = useLocale();
  const desktop = layout === "desktop";
  const [flagging, setFlagging] = useState<PublishedReport | null>(null);
  const stages = useReportStageTypes();
  const stageOf = useReportStage();
  const monthOf = useMonthWords();

  const filters = stageFilters(stages.data ?? [], summary);
  const label = (filter: StageFilter) =>
    filter.key === null
      ? t("all")
      : filter.key === OUTCOMES_FILTER
        ? t("outcomes")
        : localName(filter, locale);

  const pages: CompanyReportsPage[] = reports.data?.pages ?? [];
  const items = pages.flatMap((page) => page.items);
  const last = pages.at(-1);
  const total = last && last.enough_reports ? last.total : items.length;
  const more = Math.min(
    COMPANY_REPORTS_PAGE,
    Math.max(0, total - items.length),
  );
  const showMore = () => {
    if (!reports.isFetchingNextPage) void reports.fetchNextPage();
  };
  const showMoreWords = reports.isFetchingNextPage ? (
    <>
      <Loader2 aria-hidden className="size-4 animate-spin" />
      {t("loadingMore")}
    </>
  ) : (
    t("showMore", { count: more })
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
              onClick={() => onStageChange(filter.key)}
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
          className={cn(
            "flex flex-col items-start gap-2 p-4",
            CARD_SURFACE[layout],
          )}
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
          <Skeleton className={cn("h-28", CARD_RADIUS[layout])} />
          <Skeleton className={cn("h-28", CARD_RADIUS[layout])} />
        </div>
      ) : items.length === 0 ? (
        <p
          data-slot="company-empty-stage"
          className={cn(
            "p-4 text-center text-[13px] leading-[1.45] text-muted-foreground",
            CARD_SURFACE[layout],
          )}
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
        desktop ? (
          <Button
            type="button"
            variant="secondary"
            size="lg"
            data-action="show-more-reports"
            aria-disabled={reports.isFetchingNextPage || undefined}
            onClick={showMore}
            className="w-[200px] self-center px-5 font-semibold"
          >
            {showMoreWords}
          </Button>
        ) : (
          <button
            type="button"
            data-action="show-more-reports"
            aria-disabled={reports.isFetchingNextPage || undefined}
            onClick={showMore}
            className="flex h-[52px] w-full cursor-pointer items-center justify-center gap-2 rounded-2xl border-0 bg-muted px-5 text-[15px] font-semibold text-foreground"
          >
            {showMoreWords}
          </button>
        )
      ) : null}

      <FlagReportSheet
        companyId={companyId}
        report={flagging}
        stage={flagging ? stageOf(flagging) : ""}
        month={flagging ? monthOf(flagging.month) : ""}
        onClose={() => setFlagging(null)}
        fallbackFocus={headingRef}
      />
    </>
  );
}
