"use client";

import { useLocale, useTranslations } from "next-intl";

import { useFormatNumber } from "@/i18n/format-number";
import { endedCounts, localName, topicLabel } from "@/lib/company-reports";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

type Summary = Extract<CompanyProfile, { enough_reports: true }>["summary"];

const CARD = "flex flex-col rounded-[20px] bg-surface p-4 shadow-card";

/**
 * The reports' summary (CompanyReports, DeskCompany; R-017): the average
 * difficulty per stage, the topics that came up with their counts, and how
 * the process ended. Shown only above the floor.
 */
export function ReportSummary({ summary }: { summary: Summary }) {
  const t = useTranslations("companyPage");
  const locale = useLocale();
  const formatNumber = useFormatNumber();
  const ended = endedCounts(summary.outcomes);

  return (
    <>
      {summary.stages.length > 0 ? (
        <div data-slot="company-stages" className={`${CARD} gap-3`}>
          <p className="text-sm font-semibold">{t("stagesTitle")}</p>
          {summary.stages.map((stage) => {
            const name = localName(stage, locale);
            const average = formatNumber(stage.avg_difficulty, 1);
            return (
              <div
                key={stage.stage_type}
                data-stage={stage.stage_type}
                className="grid grid-cols-[96px_minmax(0,1fr)_56px] items-center gap-2.5"
              >
                <span className="truncate text-sm">{name}</span>
                <span
                  role="img"
                  aria-label={t("stageAria", {
                    stage: name,
                    average,
                    count: stage.reports,
                  })}
                  className="block h-2 overflow-hidden rounded-full bg-muted"
                >
                  <span
                    className="block h-full rounded-full bg-primary"
                    style={{ width: `${(stage.avg_difficulty / 5) * 100}%` }}
                  />
                </span>
                <span
                  aria-hidden="true"
                  className="text-right font-numeric text-[13px]"
                >
                  <b>{average}</b>
                  <span className="text-muted-foreground">
                    {" · "}
                    {formatNumber(stage.reports)}
                  </span>
                </span>
              </div>
            );
          })}
          <p className="text-[13px] leading-[1.45] text-muted-foreground">
            {t("stagesHint")}
          </p>
        </div>
      ) : null}

      <div data-slot="company-topics" className={`${CARD} gap-2.5`}>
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
        <p
          data-slot="company-ended"
          className={
            summary.top_topics.length > 0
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
