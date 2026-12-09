"use client";

import { useId } from "react";
import { useTranslations } from "next-intl";

import {
  PhoneLoadable,
  PhoneSkeleton,
  PhoneSkeletonCard,
  type PhoneLoad,
} from "@/components/phone/phone-load";
import { useFormatNumber } from "@/i18n/format-number";
import { FUNNEL_STAGES, type FunnelRow } from "@/lib/funnel";

/** A section's error inside the card: the card is already drawn. */
const INSET_ERROR = "mt-4 rounded-none bg-transparent p-0 shadow-none";

/**
 * v2/Insights' Funnel card, on the Today board since the owner, 2026-12-09:
 * "move funnel insigts to dashboard as a new panel and remove the page".
 * Applied, Screening, Technical and Offer, each a count and a whole percent
 * of Applied with its bar.
 */
export function PhoneFunnelCard({
  funnel,
}: {
  funnel: PhoneLoad<readonly FunnelRow[]>;
}) {
  const t = useTranslations("dashboard.funnel");
  const tStage = useTranslations("phone.pipeline.stage");
  const tStats = useTranslations("phone.today.stats");
  const formatNumber = useFormatNumber();
  const titleId = useId();

  return (
    <section
      aria-labelledby={titleId}
      data-slot="today-funnel"
      className="ph-card-lg"
    >
      <h2 id={titleId} className="ph-h2-sm">
        {t("title")}
      </h2>
      <p className="ph-sub">{t("description")}</p>
      <PhoneLoadable
        state={funnel}
        errorClassName={INSET_ERROR}
        loading={
          <PhoneSkeleton label={tStats("loading")}>
            <PhoneSkeletonCard className="mt-4 h-[176px] rounded-lg bg-muted shadow-none" />
          </PhoneSkeleton>
        }
      >
        {(rows) => (
          <div className="ph-fn">
            {FUNNEL_STAGES.map((stage, index) => {
              const row = rows.find((r) => r.stage === stage) ?? {
                stage,
                count: 0,
                percent: 0,
              };
              return (
                <div key={stage} data-stage={stage}>
                  <div className="ph-fn-head">
                    <span className="ph-fn-label">{tStage(stage)}</span>
                    <span>
                      <span className="ph-mono ph-fn-n">
                        {formatNumber(row.count)}
                      </span>{" "}
                      <span className="ph-mono ph-fn-pct">
                        {formatNumber(row.percent)}%
                      </span>
                    </span>
                  </div>
                  <div aria-hidden="true" className="ph-fn-track">
                    <div
                      data-step={index}
                      className="ph-fn-fill"
                      style={{ width: `${Math.max(row.percent, 3)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </PhoneLoadable>
    </section>
  );
}
