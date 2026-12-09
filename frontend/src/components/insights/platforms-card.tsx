"use client";

import { useId } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";

import { BetaBadge } from "@/components/features/beta-badge";
import {
  PlatformLegend,
  PlatformRates,
} from "@/components/insights/platform-rates";
import { PhoneAlertCard } from "@/components/phone/phone-state-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useHasFeature } from "@/hooks/use-features";
import { usePlatformInsights } from "@/hooks/use-platform-insights";
import { errorWords } from "@/lib/api-error-message";
import { cardPlatforms, type CardPick } from "@/lib/platform-insights";
import { cn } from "@/lib/utils";
import type { PlatformInsight } from "@/services/types/statistics";

export const PLATFORMS_HREF = "/insights/platforms";

const CARD_SUB: Record<CardPick, "cardSub" | "cardSubMixed" | "cardSubBest"> = {
  used: "cardSub",
  mixed: "cardSubMixed",
  best: "cardSubBest",
};

export interface PlatformsCardViewProps {
  /** `null` while loading. */
  rows: readonly PlatformInsight[] | null;
  error?: { message: string; onRetry: () => void; retrying?: boolean } | null;
  /** The feature is in beta: the card says so. */
  beta: boolean;
  /** InsightsCard (below md) or DeskInsights (md and up). */
  layout: "phone" | "desktop";
  className?: string;
}

/**
 * The "Job platforms" card (InsightsCard, DeskInsights; R-031, R-035): the
 * three platforms the user used most (none used: the three best overall),
 * everyone's reply rate against the user's own, and "See all" to the
 * Platforms page. Props in, the board out.
 */
export function PlatformsCardView({
  rows,
  error,
  beta,
  layout,
  className,
}: PlatformsCardViewProps) {
  const t = useTranslations("platformInsights");
  const titleId = useId();
  const picked = rows ? cardPlatforms(rows) : null;
  const desktop = layout === "desktop";

  return (
    <section
      aria-labelledby={titleId}
      data-slot="platforms-card"
      data-layout={layout}
      className={cn(
        "flex min-w-0 flex-col gap-3.5 rounded-[20px] bg-surface shadow-card",
        desktop ? "gap-4 p-[22px]" : "p-4",
        className,
      )}
    >
      <div
        className={cn(
          "flex flex-wrap gap-3",
          desktop ? "items-end" : "flex-col gap-3.5",
        )}
      >
        <div className="min-w-0 flex-[1_1_260px]">
          <div className="flex items-center gap-2">
            <h2 id={titleId} className="text-lg font-bold text-foreground">
              {t("title")}
            </h2>
            {beta ? <BetaBadge size="sm" /> : null}
          </div>
          <p className="mt-0.5 text-[13px] leading-[1.45] text-muted-foreground">
            {t(CARD_SUB[picked?.pick ?? "used"])}
          </p>
        </div>
        <PlatformLegend />
      </div>

      {error && !desktop ? (
        // The phone's failed-load card (its Try again is 44px tall), flush
        // inside this card.
        <PhoneAlertCard
          data-slot="platforms-card-error"
          className="bg-transparent p-0 shadow-none"
          title={t("loadError")}
          body={error.message}
          retryLabel={t("retry")}
          onRetry={error.onRetry}
          retrying={error.retrying}
        />
      ) : error ? (
        <div
          role="alert"
          data-slot="platforms-card-error"
          className="flex flex-col items-start gap-2"
        >
          <p className="text-[13px] text-muted-foreground">
            {t("loadError")} {error.message}
          </p>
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
      ) : picked === null ? (
        <div
          role="status"
          aria-label={t("loading")}
          className="flex flex-col gap-3"
        >
          <Skeleton className="h-12 rounded-lg" />
          <Skeleton className="h-12 rounded-lg" />
          <Skeleton className="h-12 rounded-lg" />
        </div>
      ) : picked.rows.length === 0 ? (
        <p
          data-slot="platforms-card-empty"
          className="text-[13px] text-muted-foreground"
        >
          {t("cardEmpty")}
        </p>
      ) : (
        <ul className="m-0 flex list-none flex-col p-0">
          {picked.rows.map((row, index) => (
            <li
              key={row.platform_id}
              data-platform={row.platform_id}
              className={cn(
                index > 0 && "mt-3.5 border-t border-border pt-3.5",
              )}
            >
              {desktop ? (
                <div className="grid grid-cols-[180px_minmax(0,1fr)] items-center gap-4">
                  <span className="min-w-0">
                    <span className="block truncate text-[15px] font-semibold">
                      {row.name}
                    </span>
                    <YourApplications row={row} />
                  </span>
                  <PlatformRates row={row} />
                </div>
              ) : (
                <>
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="min-w-0 truncate text-[15px] font-semibold">
                      {row.name}
                    </span>
                    <YourApplications row={row} />
                  </div>
                  <PlatformRates row={row} />
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      {rows && rows.length > 0 ? (
        <Link
          href={PLATFORMS_HREF}
          data-action="see-all-platforms"
          className="-mb-2 flex min-h-11 items-center justify-between border-t border-border text-[15px] font-semibold text-primary hover:text-accent-foreground"
        >
          {t("seeAll", { count: rows.length })}
          <ChevronRight aria-hidden="true" className="size-[18px]" />
        </Link>
      ) : null}
    </section>
  );
}

function YourApplications({ row }: { row: PlatformInsight }) {
  const t = useTranslations("platformInsights");
  const count = row.you?.applications ?? 0;
  if (count === 0) return null;
  return (
    <span className="block shrink-0 text-xs text-muted-foreground">
      {t("yourApps", { count })}
    </span>
  );
}

/**
 * The card, wired: shown only with `platform_insights` (R-036). Without
 * it nothing renders and no request goes out; the Insights page around it
 * is open to everyone.
 */
export function PlatformsCard({
  layout,
  className,
}: {
  layout: "phone" | "desktop";
  className?: string;
}) {
  const { has, stage } = useHasFeature("platform_insights");
  if (!has) return null;
  return (
    <PlatformsCardData
      layout={layout}
      beta={stage === "beta"}
      className={className}
    />
  );
}

function PlatformsCardData({
  layout,
  beta,
  className,
}: {
  layout: "phone" | "desktop";
  beta: boolean;
  className?: string;
}) {
  const query = usePlatformInsights();
  return (
    <PlatformsCardView
      layout={layout}
      beta={beta}
      className={className}
      rows={query.data?.items ?? null}
      error={
        query.isError
          ? {
              message: errorWords(query.error),
              onRetry: () => void query.refetch(),
              retrying: query.isFetching,
            }
          : null
      }
    />
  );
}
