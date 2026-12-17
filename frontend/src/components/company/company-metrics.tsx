"use client";

import { useLocale, useTranslations } from "next-intl";

import {
  CARD_SURFACE,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { Skeleton } from "@/components/ui/skeleton";
import { useCompanyMetrics } from "@/hooks/use-company-reports";
import { useFormatNumber } from "@/i18n/format-number";
import { localName } from "@/lib/company-reports";
import { cn } from "@/lib/utils";
import type { CompanyMetrics } from "@/services/interfaces/i-company-service";

type Layout = CompanyLayout;
type Enough = Extract<CompanyMetrics, { enough_data: true }>;

const card = (layout: Layout) => cn("flex flex-col", CARD_SURFACE[layout]);

/** Points from the average still read as "on the average". */
export const NEAR_AVERAGE = 5;

export type ScoreStanding = "above" | "near" | "below";

/** Where a score stands against the average of every company. */
export function scoreStanding(score: number, average: number): ScoreStanding {
  const gap = score - average;
  return gap > NEAR_AVERAGE ? "above" : gap < -NEAR_AVERAGE ? "below" : "near";
}

/** The pill a score wears in a list: green above, amber below, plain near. */
export const STANDING_PILL: Record<ScoreStanding, string> = {
  // A score pill's shape is the app's badge-sized rounding, at both widths.
  above: "bg-success/15 text-success",
  near: "bg-muted text-foreground",
  below: "bg-warning/15 text-warning",
};

const STANDING_BAR: Record<ScoreStanding, string> = {
  above: "bg-success",
  near: "bg-primary",
  below: "bg-warning",
};

const percent = (rate: number) => Math.round(rate * 100);

/**
 * The line under the company's name: how many applications the numbers
 * rest on. Nothing below the floor or while loading.
 */
export function CompanyBasis({
  companyId,
  className,
}: {
  companyId: string;
  className?: string;
}) {
  const t = useTranslations("companyMetrics");
  const metrics = useCompanyMetrics(companyId);
  const data = metrics.data;
  if (!data?.enough_data) return null;
  return (
    <p
      data-slot="company-basis"
      className={cn("text-[13px] text-muted-foreground", className)}
    >
      {t("basedOn", { count: data.applications })}
    </p>
  );
}

/**
 * The company's summary row (ADR-0032): the Applika score against the
 * average, the reply rate, the median days to the first reply and the offer
 * rate. Below the floor only the rule; loading, a skeleton; failed, a line.
 */
export function CompanySummary({
  companyId,
  layout,
}: {
  companyId: string;
  layout: Layout;
}) {
  const t = useTranslations("companyMetrics");
  const metrics = useCompanyMetrics(companyId);
  const desktop = layout === "desktop";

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
        <Skeleton
          className={cn("h-32", desktop ? "rounded-xl" : "rounded-[20px]")}
        />
      </div>
    );
  }
  if (!data.enough_data) {
    return (
      <div
        data-slot="company-metrics"
        data-enough="false"
        className={cn(card(layout), "gap-1.5 p-4", desktop && "p-5")}
      >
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
      bar: percent(data.response_rate),
    },
    {
      key: "days",
      label: t("days"),
      value:
        data.median_days_to_reply === null
          ? t("unknown")
          : t("daysValue", { days: data.median_days_to_reply }),
      bar: null,
    },
    {
      key: "offer",
      label: t("offerRate"),
      value: t("percent", { value: percent(data.offer_rate) }),
      bar: percent(data.offer_rate),
    },
  ];

  return (
    <section
      aria-label={t("title")}
      data-slot="company-metrics"
      data-enough="true"
      className={cn(
        "grid gap-3",
        desktop && "grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-3.5",
      )}
    >
      <ScoreCard
        score={data.score}
        average={data.average_score}
        layout={layout}
      />
      <dl
        className={cn(
          "m-0",
          desktop
            ? "contents"
            : cn(card(layout), "grid grid-cols-3 gap-2 px-[18px] py-4"),
        )}
      >
        {stats.map((stat) => (
          <div
            key={stat.key}
            data-stat={stat.key}
            className={cn(
              "flex min-w-0",
              desktop
                ? cn(card(layout), "gap-2 p-5")
                : "flex-col-reverse justify-end gap-1",
            )}
          >
            <dt
              className={cn(
                "text-muted-foreground",
                desktop ? "text-[13px]" : "text-xs leading-[1.3]",
              )}
            >
              {stat.label}
            </dt>
            <dd
              className={cn(
                "m-0 font-numeric leading-none font-bold tracking-[-0.02em]",
                desktop ? "text-[30px]" : "text-xl",
              )}
            >
              {stat.value}
              {desktop && stat.bar !== null ? (
                <span
                  aria-hidden="true"
                  className="mt-3 block h-1.5 overflow-hidden rounded-full bg-muted"
                >
                  <span
                    className="block h-full rounded-full bg-primary"
                    style={{ width: `${stat.bar}%` }}
                  />
                </span>
              ) : null}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/**
 * The company's detail cards (ADR-0032): how far applications get, stage by
 * stage, and the most applied roles. Nothing below the floor or before the
 * numbers answer: the summary row says that.
 */
export function CompanyMetricsDetails({
  companyId,
  layout,
}: {
  companyId: string;
  layout: Layout;
}) {
  const metrics = useCompanyMetrics(companyId);
  const data = metrics.data;
  if (!data?.enough_data) return null;
  return (
    <>
      {data.stages.length > 0 ? (
        <StagesCard stages={data.stages} layout={layout} />
      ) : null}
      {data.top_roles.length > 0 ? (
        <RolesCard roles={data.top_roles} layout={layout} />
      ) : null}
    </>
  );
}

function StagesCard({
  stages,
  layout,
}: {
  stages: Enough["stages"];
  layout: Layout;
}) {
  const t = useTranslations("companyMetrics");
  const locale = useLocale();
  const formatNumber = useFormatNumber();
  const desktop = layout === "desktop";
  return (
    <section
      data-slot="company-funnel"
      className={cn(card(layout), "gap-3", desktop ? "p-5" : "p-4")}
    >
      <h2 className="text-[15px] font-bold">{t("stagesTitle")}</h2>
      {stages.map((stage) => {
        const name = localName(stage, locale);
        const value = percent(stage.rate);
        return (
          <div
            key={stage.stage_type}
            data-stage={stage.stage_type}
            className="grid grid-cols-[96px_minmax(0,1fr)_44px] items-center gap-2.5"
          >
            <span className="truncate text-[13px]">{name}</span>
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
    </section>
  );
}

function RolesCard({
  roles,
  layout,
}: {
  roles: Enough["top_roles"];
  layout: Layout;
}) {
  const t = useTranslations("companyMetrics");
  const formatNumber = useFormatNumber();
  return (
    <section
      className={cn(
        card(layout),
        "gap-2.5",
        layout === "desktop" ? "p-5" : "p-4",
      )}
    >
      <h2 className="text-[15px] font-bold">{t("rolesTitle")}</h2>
      <ol
        data-slot="company-roles"
        className="m-0 flex list-none flex-col gap-2.5 p-0"
      >
        {roles.map((role, index) => (
          <li key={role.name} className="flex items-center gap-2.5 text-sm">
            <span
              aria-hidden="true"
              className="flex size-[22px] flex-none items-center justify-center rounded-sm bg-muted font-numeric text-[11px] font-bold text-muted-foreground"
            >
              {formatNumber(index + 1)}
            </span>
            <span className="min-w-0 flex-1 break-words">{role.name}</span>
            <span className="flex-none text-xs text-muted-foreground">
              {t("total", { count: role.applications })}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

const RING = 2 * Math.PI * 42;

/** The Applika score as a ring, and how it compares with the average. */
function ScoreCard({
  score,
  average,
  layout,
}: {
  score: number;
  average: number;
  layout: Layout;
}) {
  const t = useTranslations("companyMetrics");
  const standing = scoreStanding(score, average);
  const desktop = layout === "desktop";
  const tone = {
    above: { ring: "text-success", chip: "bg-success/10 text-success" },
    near: { ring: "text-primary", chip: "bg-muted text-foreground" },
    below: { ring: "text-warning", chip: "bg-warning/10 text-warning" },
  }[standing];

  return (
    <div
      data-slot="company-score"
      data-standing={standing}
      className={cn(
        card(layout),
        "flex-row items-center gap-4",
        desktop ? "p-5" : "p-4",
      )}
    >
      <div
        className={cn(
          "relative flex-none",
          desktop ? "size-[76px]" : "size-20",
        )}
      >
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
            strokeWidth="10"
            className="text-muted"
          />
          <circle
            cx="50"
            cy="50"
            r="42"
            fill="none"
            stroke="currentColor"
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={`${(score / 100) * RING} ${RING}`}
            className={tone.ring}
          />
        </svg>
        <span className="absolute inset-0 flex items-center justify-center font-numeric text-[26px] font-bold">
          {score}
        </span>
      </div>
      <div className="flex min-w-0 flex-col items-start gap-1.5">
        <h2 className="text-[15px] font-semibold">{t("score")}</h2>
        <span
          className={cn(
            "rounded-md px-2 py-1 text-xs leading-none font-semibold",
            tone.chip,
          )}
        >
          {t(standing)}
        </span>
        <p className="text-xs text-muted-foreground">
          {t("scoreHint", { average })}
        </p>
      </div>
    </div>
  );
}

/** A score's bar against the average's mark, for a ranked list. */
export function ScoreBar({
  score,
  average,
  className,
}: {
  score: number;
  average: number;
  className?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={cn("relative block h-1.5 rounded-full bg-muted", className)}
    >
      <span
        className={cn(
          "absolute inset-y-0 left-0 rounded-full",
          STANDING_BAR[scoreStanding(score, average)],
        )}
        style={{ width: `${score}%` }}
      />
      <span
        className="absolute -top-1 h-3.5 w-0.5 rounded-sm bg-foreground/55"
        style={{ left: `${average}%` }}
      />
    </span>
  );
}
