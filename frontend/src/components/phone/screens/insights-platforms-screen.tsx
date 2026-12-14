"use client";

import { useId } from "react";
import { useTranslations } from "next-intl";

import {
  PlatformLegend,
  PlatformRates,
} from "@/components/insights/platform-rates";
import {
  ReplyDefinition,
  type PlatformsViewProps,
} from "@/components/insights/platforms-desktop";
import { PhoneTopBarEnd } from "@/components/layout/phone-shell";
import { PhonePill } from "@/components/phone/phone-pill";
import { PhoneSegmented } from "@/components/phone/phone-segmented";
import {
  PhoneAlertCard,
  PhoneEmptyCard,
} from "@/components/phone/phone-state-card";
import {
  PhoneSkeleton,
  PhoneSkeletonCard,
} from "@/components/phone/phone-load";
import { useFormatNumber } from "@/i18n/format-number";
import type { PlatformSort } from "@/lib/platform-insights";
import type { PlatformInsight } from "@/services/types/statistics";

/**
 * Platforms below md (R-031..R-035): every platform, best for everyone
 * (the default) or most used by the user, each with everyone's rate and
 * the user's, the sample everyone's rests on, and what a reply is. The
 * shell's back bar returns to Insights.
 */
export function InsightsPlatformsScreenView({
  rows,
  minUsers,
  error,
  sort,
  onSortChange,
  beta,
}: PlatformsViewProps) {
  const t = useTranslations("platformInsights");
  const tFeatures = useTranslations("features");
  const sortId = useId();

  return (
    <div
      data-slot="phone-insights-platforms"
      className="ph-app flex flex-col gap-4 px-5 pt-1 pb-10"
    >
      {beta ? (
        <PhoneTopBarEnd>
          <PhonePill>{tFeatures("beta")}</PhonePill>
        </PhoneTopBarEnd>
      ) : null}
      <div>
        <h1 className="ph-h1 text-[28px]">{t("title")}</h1>
        <p className="ph-hint mt-1.5 text-sm">{t("pageSub")}</p>
      </div>

      <span id={sortId} className="ph-sr">
        {t("sortLabel")}
      </span>
      <PhoneSegmented<PlatformSort>
        labelledBy={sortId}
        value={sort}
        onValueChange={onSortChange}
        segments={[
          { value: "best", label: t("sortBest") },
          { value: "mostUsed", label: t("sortMostUsed") },
        ]}
      />

      <PlatformLegend />

      {error ? (
        <PhoneAlertCard
          data-slot="platforms-error"
          title={t("loadError")}
          body={error.message}
          retryLabel={t("retry")}
          onRetry={error.onRetry}
          retrying={error.retrying}
        />
      ) : rows === null ? (
        <PhoneSkeleton label={t("loading")}>
          <PhoneSkeletonCard className="h-[320px]" />
        </PhoneSkeleton>
      ) : rows.length === 0 ? (
        <PhoneEmptyCard data-slot="platforms-empty" title={t("empty")} />
      ) : (
        <ul className="ph-card-lg m-0 list-none px-4 py-1">
          {rows.map((row, index) => (
            <li
              key={row.platform_id}
              data-platform={row.platform_id}
              className={index > 0 ? "border-t border-border py-3.5" : "py-3.5"}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 truncate text-[15px] font-semibold">
                  {row.name}
                </span>
                <Sample row={row} />
              </div>
              <PlatformRates row={row} />
            </li>
          ))}
        </ul>
      )}

      <ReplyDefinition minUsers={minUsers} />
    </div>
  );
}

/** "1,240 apps · 230 people · 21 yours": no number below the floor. */
function Sample({ row }: { row: PlatformInsight }) {
  const t = useTranslations("platformInsights");
  const formatNumber = useFormatNumber();
  const parts: string[] = [];
  if (row.everyone) {
    parts.push(
      t("sample", {
        apps: row.everyone.applications,
        people: row.everyone.users ?? 0,
      }),
    );
  }
  if (row.you) {
    parts.push(t("sampleYours", { count: formatNumber(row.you.applications) }));
  }
  if (parts.length === 0) return null;
  return (
    <span className="shrink-0 text-right text-xs text-muted-foreground">
      {parts.join(" · ")}
    </span>
  );
}
