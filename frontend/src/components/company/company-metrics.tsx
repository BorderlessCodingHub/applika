"use client";

import { useLocale, useTranslations } from "next-intl";

import { Skeleton } from "@/components/ui/skeleton";
import { useCompanyMetrics } from "@/hooks/use-company-reports";
import { useFormatNumber } from "@/i18n/format-number";
import { localName } from "@/lib/company-reports";
import { cn } from "@/lib/utils";

const CARD = "flex flex-col gap-3 rounded-[20px] bg-surface p-4 shadow-card";

/**
 * The company's application metrics (ADR-0032): reply rate, median days to
 * the first reply, offer rate and the share reaching each stage. Below the
 * floor only the rule. Also the total of applications and the most applied
 * roles.
 */
export function CompanyMetricsSection({
  companyId,
  layout,
}: {
  companyId: string;
  layout: "phone" | "desktop";
}) {
  const t = useTranslations("companyMetrics");
  const locale = useLocale();
  const formatNumber = useFormatNumber();
  const metrics = useCompanyMetrics(companyId);
  const percent = (rate: number) => Math.round(rate * 100);

  if (metrics.isError && !metrics.data) {
    return (
      <p role="alert" className="text-sm text-muted-foreground">
        {t("loadError")}
      </p>
    );
  }
  const data = metrics.data;
  if (!data) {
    return (
      <div role="status" aria-label={t("loading")}>
        <Skeleton className="h-32 rounded-[20px]" />
      </div>
    );
  }
  if (!data.enough_data) {
    return (
      <div data-slot="company-metrics" data-enough="false" className={CARD}>
        <p className="text-sm font-semibold">{t("notEnough")}</p>
        <p className="text-[13px] leading-[1.45] text-muted-foreground">
          {t("notEnoughHint", { count: data.min_users })}
        </p>
      </div>
    );
  }

  const stats = [
    {
      key: "response",
      label: t("responseRate"),
      value: t("percent", { value: percent(data.response_rate) }),
    },
    {
      key: "days",
      label: t("days"),
      value:
        data.median_days_to_reply === null
          ? t("unknown")
          : t("daysValue", { days: data.median_days_to_reply }),
    },
    {
      key: "offer",
      label: t("offerRate"),
      value: t("percent", { value: percent(data.offer_rate) }),
    },
  ];

  return (
    <>
      <ScoreCard score={data.score} average={data.average_score} />
      <div data-slot="company-metrics" data-enough="true" className={CARD}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h2 className="text-sm font-semibold">{t("title")}</h2>
          <p className="text-[13px] text-muted-foreground">
            {t("total", { count: data.applications })}
          </p>
        </div>
        <dl className="m-0 grid grid-cols-3 gap-2">
          {stats.map((stat) => (
            <div
              key={stat.key}
              data-stat={stat.key}
              className="flex min-w-0 flex-col-reverse justify-end gap-1"
            >
              <dt className="text-[13px] leading-[1.3] text-muted-foreground">
                {stat.label}
              </dt>
              <dd
                className={cn(
                  "m-0 font-numeric font-bold",
                  layout === "desktop" ? "text-[28px]" : "text-[20px]",
                )}
              >
                {stat.value}
              </dd>
            </div>
          ))}
        </dl>
        {data.stages.length > 0 ? (
          <>
            <p className="text-sm font-semibold">{t("stagesTitle")}</p>
            {data.stages.map((stage) => {
              const name = localName(stage, locale);
              const value = percent(stage.rate);
              return (
                <div
                  key={stage.stage_type}
                  data-stage={stage.stage_type}
                  className="grid grid-cols-[96px_minmax(0,1fr)_48px] items-center gap-2.5"
                >
                  <span className="truncate text-sm">{name}</span>
                  <span
                    role="img"
                    aria-label={t("stageAria", { stage: name, value })}
                    className="block h-2 overflow-hidden rounded-full bg-muted"
                  >
                    <span
                      className="block h-full rounded-full bg-primary"
                      style={{ width: `${value}%` }}
                    />
                  </span>
                  <span
                    aria-hidden="true"
                    className="text-right font-numeric text-[13px] font-bold"
                  >
                    {t("percent", { value: formatNumber(value) })}
                  </span>
                </div>
              );
            })}
          </>
        ) : null}
        {data.top_roles.length > 0 ? (
          <>
            <p className="text-sm font-semibold">{t("rolesTitle")}</p>
            <ul
              data-slot="company-roles"
              className="m-0 flex list-none flex-col gap-2 p-0"
            >
              {data.top_roles.map((role) => (
                <li
                  key={role.name}
                  className="flex items-baseline justify-between gap-3 text-sm"
                >
                  <span className="min-w-0 break-words">{role.name}</span>
                  <span className="flex-none text-[13px] text-muted-foreground">
                    {t("total", { count: role.applications })}
                  </span>
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </div>
    </>
  );
}

/** Points from the average still read as "on the average". */
const NEAR_AVERAGE = 5;
const RING = 2 * Math.PI * 42;

/** The Applika score as a ring, and how it compares with the average. */
function ScoreCard({ score, average }: { score: number; average: number }) {
  const t = useTranslations("companyMetrics");
  const gap = score - average;
  const standing =
    gap > NEAR_AVERAGE ? "above" : gap < -NEAR_AVERAGE ? "below" : "near";
  const tone = {
    above: { ring: "text-success", chip: "bg-success/10 text-success" },
    near: { ring: "text-primary", chip: "bg-muted text-foreground" },
    below: { ring: "text-warning", chip: "bg-warning/10 text-warning" },
  }[standing];

  return (
    <div
      data-slot="company-score"
      data-standing={standing}
      className="flex items-center gap-4 rounded-[20px] bg-surface p-4 shadow-card"
    >
      <div className="relative size-24 flex-none">
        <svg
          viewBox="0 0 100 100"
          aria-hidden="true"
          className="size-full -rotate-90"
        >
          <circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="currentColor"
            strokeWidth="9"
            className="text-muted"
          />
          <circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="currentColor"
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={`${(score / 100) * RING} ${RING}`}
            className={tone.ring}
          />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center font-numeric text-[30px] font-bold">
          {score}
        </span>
      </div>
      <div className="flex min-w-0 flex-col items-start gap-1.5">
        <h2 className="text-base font-semibold">{t("score")}</h2>
        <span
          className={cn(
            "rounded-full px-2.5 py-1 text-[13px] leading-none font-semibold",
            tone.chip,
          )}
        >
          {t(standing)}
        </span>
        <p className="text-[13px] text-muted-foreground">
          {t("scoreHint", { average })}
        </p>
      </div>
    </div>
  );
}
