"use client";

import { useTranslations } from "next-intl";

import { useFormatNumber } from "@/i18n/format-number";
import { wholePercent } from "@/lib/platform-insights";
import { cn } from "@/lib/utils";
import type { PlatformInsight } from "@/services/types/statistics";

/** The legend: everyone's bars are muted, the user's are primary. */
export function PlatformLegend({ className }: { className?: string }) {
  const t = useTranslations("platformInsights");
  return (
    <div
      aria-hidden="true"
      data-slot="platform-legend"
      className={cn(
        "flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground",
        className,
      )}
    >
      <span className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-[3px] bg-muted-foreground" />
        {t("everyone")}
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-2.5 rounded-[3px] bg-primary" />
        {t("you")}
      </span>
    </div>
  );
}

/** A rate's bar: at least a sliver once there is a number. */
export function RateBar({
  rate,
  tone,
  label,
  className,
}: {
  rate: number;
  tone: "everyone" | "you";
  /** Read instead of the drawing. */
  label?: string;
  className?: string;
}) {
  return (
    <span
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn(
        "block h-2 min-w-0 overflow-hidden rounded-full bg-muted",
        className,
      )}
    >
      <span
        data-tone={tone}
        className={cn(
          "block h-full min-w-1 rounded-full",
          tone === "you" ? "bg-primary" : "bg-muted-foreground",
        )}
        style={{ width: `${wholePercent(rate)}%` }}
      />
    </span>
  );
}

/**
 * A platform's two rows, "All" and "You" (InsightsCard, Platforms): a bar
 * and a whole percentage, or the words below the floor ("Not enough data
 * yet") and with no application ("You haven't applied here").
 */
export function PlatformRates({ row }: { row: PlatformInsight }) {
  const t = useTranslations("platformInsights");
  const formatNumber = useFormatNumber();
  const percent = (rate: number) => `${formatNumber(wholePercent(rate))}%`;

  return (
    <div
      data-slot="platform-rates"
      className="mt-2 grid grid-cols-[34px_minmax(0,1fr)_44px] items-center gap-x-2 gap-y-1.5"
    >
      <span className="text-xs text-muted-foreground">{t("allShort")}</span>
      {row.everyone ? (
        <>
          <RateBar
            tone="everyone"
            rate={row.everyone.rate}
            label={t("allAria", {
              name: row.name,
              rate: percent(row.everyone.rate),
            })}
          />
          <span
            data-slot="platform-everyone"
            className="text-right font-numeric text-[13px]"
          >
            {percent(row.everyone.rate)}
          </span>
        </>
      ) : (
        <span
          data-slot="platform-not-enough"
          className="col-span-2 text-xs text-muted-foreground"
        >
          {t("notEnough")}
        </span>
      )}
      <span className="text-xs text-muted-foreground">{t("youShort")}</span>
      {row.you ? (
        <>
          <RateBar
            tone="you"
            rate={row.you.rate}
            label={t("youAria", {
              name: row.name,
              rate: percent(row.you.rate),
              count: row.you.applications,
            })}
          />
          <span
            data-slot="platform-you"
            className="text-right font-numeric text-[13px] font-bold"
          >
            {percent(row.you.rate)}
          </span>
        </>
      ) : (
        <span
          data-slot="platform-not-applied"
          className="col-span-2 text-xs text-muted-foreground"
        >
          {t("notApplied")}
        </span>
      )}
    </div>
  );
}
