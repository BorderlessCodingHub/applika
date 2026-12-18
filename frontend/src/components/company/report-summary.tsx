"use client";

import { useLocale, useTranslations } from "next-intl";

import {
  CARD_SURFACE,
  INSET_SURFACE,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { useFormatNumber } from "@/i18n/format-number";
import { endedCounts, localName, topicLabel } from "@/lib/company-reports";
import { cn } from "@/lib/utils";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

type Summary = Extract<CompanyProfile, { enough_reports: true }>["summary"];

const STEPS = [1, 2, 3, 4, 5] as const;

/**
 * The reports' summary (CompanyReports, DeskCompany; R-017): the average
 * difficulty per stage as a five-step meter (a tile each at md and up), the
 * topics that came up with their counts, and how the process ended, as a
 * split bar and in words. Shown only above the floor.
 */
export function ReportSummary({
  summary,
  layout,
}: {
  summary: Summary;
  layout: CompanyLayout;
}) {
  const desktop = layout === "desktop";
  const card = cn(
    "flex flex-col",
    CARD_SURFACE[layout],
    desktop ? "p-5" : "p-4",
  );
  const t = useTranslations("companyPage");
  const locale = useLocale();
  const formatNumber = useFormatNumber();
  const ended = endedCounts(summary.outcomes);

  return (
    <>
      {summary.stages.length > 0 ? (
        <div data-slot="company-stages" className={cn(card, "gap-3")}>
          <p className="text-sm font-semibold">{t("stagesTitle")}</p>
          <div
            className={cn(
              desktop
                ? "grid grid-cols-[repeat(auto-fit,minmax(130px,1fr))] gap-2.5"
                : "flex flex-col gap-3",
            )}
          >
            {summary.stages.map((stage) => {
              const name = localName(stage, locale);
              const average = formatNumber(stage.avg_difficulty, 1);
              const meter = (
                <span
                  role="img"
                  aria-label={t("stageAria", {
                    stage: name,
                    average,
                    count: stage.reports,
                  })}
                  className="grid grid-cols-5 gap-[3px]"
                >
                  {STEPS.map((step) => (
                    <span
                      key={step}
                      className={cn(
                        "block h-1.5 rounded-full",
                        step <= Math.round(stage.avg_difficulty)
                          ? "bg-primary"
                          : "bg-border",
                      )}
                    />
                  ))}
                </span>
              );
              const figures = (
                <span aria-hidden="true" className="font-numeric text-[13px]">
                  {t.rich(desktop ? "stageFigures" : "stageFiguresShort", {
                    average,
                    reports: formatNumber(stage.reports),
                    b: (chunks) => (
                      <b className={desktop ? "text-xl" : undefined}>
                        {chunks}
                      </b>
                    ),
                    muted: (chunks) => (
                      <span className="text-muted-foreground">{chunks}</span>
                    ),
                  })}
                </span>
              );
              return desktop ? (
                <div
                  key={stage.stage_type}
                  data-stage={stage.stage_type}
                  className={cn(
                    "flex min-w-0 flex-col gap-2 p-3",
                    INSET_SURFACE,
                  )}
                >
                  <span className="truncate text-xs font-semibold">{name}</span>
                  {figures}
                  {meter}
                </div>
              ) : (
                <div
                  key={stage.stage_type}
                  data-stage={stage.stage_type}
                  className="grid grid-cols-[96px_minmax(0,1fr)_56px] items-center gap-2.5"
                >
                  <span className="truncate text-sm">{name}</span>
                  {meter}
                  <span className="text-right">{figures}</span>
                </div>
              );
            })}
          </div>
          <p className="text-[13px] leading-[1.45] text-muted-foreground">
            {t("stagesHint")}
          </p>
        </div>
      ) : null}

      <div data-slot="company-topics" className={cn(card, "gap-2.5")}>
        {summary.top_topics.length > 0 ? (
          <>
            <p className="text-sm font-semibold">{t("topicsTitle")}</p>
            <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
              {summary.top_topics.map((topic) => {
                const label = topicLabel(topic, locale);
                return (
                  <li
                    key={`${topic.label_en ?? ""}|${topic.label}`}
                    aria-label={t("topicAria", {
                      topic: label,
                      count: topic.count,
                    })}
                    className="inline-flex h-9 items-center gap-1.5 rounded-full border border-border-strong bg-background px-3 text-sm font-medium"
                  >
                    <span aria-hidden="true">{label}</span>
                    <span
                      aria-hidden="true"
                      className="font-numeric text-muted-foreground"
                    >
                      {formatNumber(topic.count)}
                    </span>
                  </li>
                );
              })}
            </ul>
          </>
        ) : null}
        {ended.denied + ended.offers > 0 ? (
          <span
            aria-hidden="true"
            className={cn(
              "flex h-2.5 gap-0.5 overflow-hidden rounded-full",
              summary.top_topics.length > 0 && "mt-1",
            )}
          >
            {ended.offers > 0 ? (
              <span className="bg-success" style={{ flexGrow: ended.offers }} />
            ) : null}
            {ended.denied > 0 ? (
              <span className="bg-warning" style={{ flexGrow: ended.denied }} />
            ) : null}
          </span>
        ) : null}
        <p
          data-slot="company-ended"
          className={
            summary.top_topics.length > 0 && ended.denied + ended.offers === 0
              ? "mt-1 border-t border-border pt-2.5 text-sm"
              : "text-sm"
          }
        >
          {ended.denied + ended.offers === 0 ? (
            <span className="text-muted-foreground">{t("endedNone")}</span>
          ) : (
            <>
              {t("ended")}{" "}
              {ended.denied > 0 ? (
                <>
                  <b>{t("endedDenied", { count: ended.denied })}</b>{" "}
                  {t("endedDeniedDetail", {
                    specific: formatNumber(ended.specific),
                    noAnswer: formatNumber(ended.noAnswer),
                  })}
                </>
              ) : null}
              {ended.denied > 0 && ended.offers > 0 ? " · " : null}
              {ended.offers > 0 ? (
                <b>{t("endedOffers", { count: ended.offers })}</b>
              ) : null}
            </>
          )}
        </p>
      </div>
    </>
  );
}
