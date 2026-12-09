"use client";

import Link from "next/link";
import { Info } from "lucide-react";
import { useTranslations } from "next-intl";

import { BetaBadge } from "@/components/features/beta-badge";
import { PlatformLegend, RateBar } from "@/components/insights/platform-rates";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useFormatNumber } from "@/i18n/format-number";
import { wholePercent, type PlatformSort } from "@/lib/platform-insights";
import { cn } from "@/lib/utils";
import type { PlatformInsight } from "@/services/types/statistics";

/** The floors everyone's rate needs, as the API applies them. */
export interface InsightFloors {
  applications: number;
  users: number;
}

export interface PlatformsViewProps {
  /** Already in `sort` order; `null` while loading. */
  rows: readonly PlatformInsight[] | null;
  /** `null` until the API answered: the definition names its floors. */
  floors: InsightFloors | null;
  error: { message: string; onRetry: () => void; retrying?: boolean } | null;
  sort: PlatformSort;
  onSortChange: (sort: PlatformSort) => void;
  beta: boolean;
}

/**
 * What a reply is and when everyone's rate shows (R-035), under the list:
 * the floors are the API's (`min_applications`, `min_users`), never
 * numbers of the web's own.
 */
export function ReplyDefinition({
  floors,
  className,
}: {
  floors: InsightFloors | null;
  className?: string;
}) {
  const t = useTranslations("platformInsights");
  if (!floors) return null;
  return (
    <div
      data-slot="reply-definition"
      className={cn(
        "flex items-start gap-2.5 rounded-2xl bg-muted px-4 py-3.5",
        className,
      )}
    >
      <Info
        aria-hidden="true"
        className="mt-px size-[18px] shrink-0 text-muted-foreground"
      />
      <p className="text-[13px] leading-[1.45] text-foreground">
        {t("replyDefinition", {
          apps: floors.applications,
          people: floors.users,
        })}
      </p>
    </div>
  );
}

/**
 * DeskPlatforms at md and up (R-031..R-035): every platform in a table,
 * sorted by everyone's reply rate (the default) or by the user's own
 * applications, the sample everyone's rate rests on, and what a reply is.
 * Below the floor the row says "Not enough data yet" and shows no number.
 */
export function PlatformsDesktopView({
  rows,
  floors,
  error,
  sort,
  onSortChange,
  beta,
}: PlatformsViewProps) {
  const t = useTranslations("platformInsights");
  const tNav = useTranslations("nav");
  const formatNumber = useFormatNumber();
  const percent = (rate: number) => `${formatNumber(wholePercent(rate))}%`;

  const sortButton = (target: PlatformSort, label: string) => (
    <button
      type="button"
      data-sort={target}
      onClick={() => onSortChange(target)}
      className={cn(
        "cursor-pointer border-0 bg-transparent p-0 text-xs font-semibold tracking-[0.06em] uppercase",
        sort === target ? "text-foreground" : "text-muted-foreground",
      )}
    >
      {label}
      {sort === target ? <span aria-hidden="true">{" ↓"}</span> : null}
    </button>
  );

  return (
    <div
      data-slot="insights-platforms-desktop"
      className="mx-auto flex max-w-[1120px] flex-col gap-5"
    >
      <p className="text-[13px] text-muted-foreground">
        <Link
          href="/dashboard"
          className="text-primary hover:text-accent-foreground"
        >
          {tNav("dashboard")}
        </Link>
        <span aria-hidden="true">{" › "}</span>
        {t("title")}
      </p>
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-[1_1_360px]">
          <div className="flex items-center gap-2.5">
            <h1 className="font-display text-[32px] font-bold tracking-tight-display text-foreground">
              {t("title")}
            </h1>
            {beta ? <BetaBadge /> : null}
          </div>
          <p className="mt-1.5 text-sm text-muted-foreground">{t("pageSub")}</p>
        </div>
        <PlatformLegend className="gap-x-5 text-[13px]" />
      </div>

      {error ? (
        <div
          role="alert"
          className="flex flex-col items-start gap-3 rounded-[20px] bg-surface p-5 shadow-card"
        >
          <p className="font-semibold">{t("loadError")}</p>
          <p className="text-sm text-muted-foreground">{error.message}</p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            aria-disabled={error.retrying || undefined}
            onClick={() => {
              if (!error.retrying) error.onRetry();
            }}
          >
            {t("retry")}
          </Button>
        </div>
      ) : rows === null ? (
        <div
          role="status"
          aria-label={t("loading")}
          className="flex flex-col gap-2"
        >
          <Skeleton className="h-12 rounded-lg" />
          <Skeleton className="h-12 rounded-lg" />
          <Skeleton className="h-12 rounded-lg" />
        </div>
      ) : rows.length === 0 ? (
        <p
          data-slot="platforms-empty"
          className="rounded-[20px] bg-surface p-5 text-center text-sm text-muted-foreground shadow-card"
        >
          {t("empty")}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-[20px] bg-surface shadow-card">
          <table className="w-full min-w-[760px] border-collapse text-sm">
            <thead>
              <tr className="text-left text-xs tracking-[0.06em] text-muted-foreground uppercase">
                <th scope="col" className="px-5 py-3.5 font-semibold">
                  {t("colPlatform")}
                </th>
                <th
                  scope="col"
                  aria-sort={sort === "best" ? "descending" : "none"}
                  className="w-[34%] px-3 py-3.5 font-semibold"
                >
                  {sortButton("best", t("colEveryone"))}
                </th>
                <th scope="col" className="px-3 py-3.5 font-semibold">
                  {t("colSample")}
                </th>
                <th scope="col" className="w-[26%] px-3 py-3.5 font-semibold">
                  {t("colYou")}
                </th>
                <th
                  scope="col"
                  aria-sort={sort === "mostUsed" ? "descending" : "none"}
                  className="px-5 py-3.5 text-right font-semibold"
                >
                  {sortButton("mostUsed", t("colApps"))}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.platform_id}
                  data-platform={row.platform_id}
                  className="border-t border-border"
                >
                  <th
                    scope="row"
                    className="px-5 py-3.5 text-left font-semibold"
                  >
                    {row.name}
                  </th>
                  <td className="px-3 py-3.5">
                    {row.everyone ? (
                      <span className="flex items-center gap-2.5">
                        <RateBar
                          tone="everyone"
                          rate={row.everyone.rate}
                          className="flex-1"
                          label={t("allAria", {
                            name: row.name,
                            rate: percent(row.everyone.rate),
                          })}
                        />
                        <span className="w-10 text-right font-numeric">
                          {percent(row.everyone.rate)}
                        </span>
                      </span>
                    ) : (
                      <span className="text-[13px] text-muted-foreground">
                        {t("notEnough")}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-3.5 font-numeric text-[13px] text-muted-foreground">
                    {row.everyone ? (
                      t("sample", {
                        apps: row.everyone.applications,
                        people: row.everyone.users ?? 0,
                      })
                    ) : (
                      <>
                        <span aria-hidden="true">—</span>
                        <span className="sr-only">{t("notEnough")}</span>
                      </>
                    )}
                  </td>
                  <td className="px-3 py-3.5">
                    {row.you ? (
                      <span className="flex items-center gap-2.5">
                        <RateBar
                          tone="you"
                          rate={row.you.rate}
                          className="flex-1"
                          label={t("youAria", {
                            name: row.name,
                            rate: percent(row.you.rate),
                            count: row.you.applications,
                          })}
                        />
                        <span className="w-10 text-right font-numeric font-bold">
                          {percent(row.you.rate)}
                        </span>
                      </span>
                    ) : (
                      <span className="text-[13px] text-muted-foreground">
                        {t("notApplied")}
                      </span>
                    )}
                  </td>
                  <td className="px-5 py-3.5 text-right font-numeric">
                    {row.you ? formatNumber(row.you.applications) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ReplyDefinition floors={floors} />
    </div>
  );
}
