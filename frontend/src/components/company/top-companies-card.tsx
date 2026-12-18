"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { Building2, ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";

import { StandingWords } from "@/components/company/company-metrics";
import {
  companiesHref,
  companyHref,
} from "@/components/company/company-reports-link";
import {
  CARD_SURFACE,
  STANDING_TONE,
  TILE_RADIUS,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { Skeleton } from "@/components/ui/skeleton";
import { useTopCompanies } from "@/hooks/use-company-reports";
import { drawCompanies, scoreStanding } from "@/lib/company-metrics";
import { companyInitials } from "@/lib/phone-format";
import { cn } from "@/lib/utils";
import type { TopCompany } from "@/services/interfaces/i-company-service";

/**
 * The dashboard's Companies card (Today below md, the dashboard at md and
 * up): three of the ten companies with most applications, drawn at random
 * on each visit, each with its Applika score, and "See all companies" to
 * the search. Nothing when there is no company to show or the read fails:
 * the rest of the dashboard does not wait on it.
 */
export function TopCompaniesCard({
  layout,
  className,
}: {
  layout: CompanyLayout;
  className?: string;
}) {
  const t = useTranslations("topCompanies");
  const tMetrics = useTranslations("companyMetrics");
  const titleId = useId();
  const top = useTopCompanies();
  const [seed] = useState(() => Math.random());
  const phone = layout === "phone";

  if (top.isError || (top.data && top.data.length === 0)) return null;
  const picked: TopCompany[] | null = top.data
    ? drawCompanies(top.data, seed)
    : null;

  return (
    <section
      aria-labelledby={titleId}
      data-slot="top-companies-card"
      data-layout={layout}
      className={cn(
        "flex min-w-0 flex-col gap-3",
        CARD_SURFACE[layout],
        phone ? "p-4" : "p-5",
        className,
      )}
    >
      <div className="flex items-center gap-3">
        <span
          aria-hidden="true"
          className={cn(
            "flex size-10 flex-none items-center justify-center bg-primary-muted text-accent-foreground",
            TILE_RADIUS[layout],
          )}
        >
          <Building2 className="size-5" />
        </span>
        <div className="min-w-0">
          <h2 id={titleId} className="text-lg font-bold tracking-[-0.01em]">
            {t("title")}
          </h2>
          <p className="text-[13px] text-muted-foreground">{t("sub")}</p>
        </div>
      </div>

      {picked === null ? (
        <div
          role="status"
          aria-label={t("loading")}
          className="flex flex-col gap-2"
        >
          <Skeleton className="h-11 rounded-lg" />
          <Skeleton className="h-11 rounded-lg" />
          <Skeleton className="h-11 rounded-lg" />
        </div>
      ) : (
        <ul className="m-0 -my-1 list-none p-0">
          {picked.map((company) => {
            const standing = scoreStanding(
              company.score,
              company.average_score,
            );
            return (
              <li
                key={company.id}
                data-company={company.id}
                className="border-t border-border/70"
              >
                <Link
                  href={companyHref(company.id)}
                  className="flex min-h-[52px] items-center gap-3 text-foreground no-underline hover:text-foreground"
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "flex size-8 flex-none items-center justify-center bg-primary-muted text-xs font-bold text-accent-foreground",
                      TILE_RADIUS[layout],
                    )}
                  >
                    {companyInitials(company.name)}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-semibold">
                      {company.name}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      {tMetrics("total", { count: company.applications })}
                    </span>
                  </span>
                  <span
                    className={cn(
                      "min-w-10 flex-none rounded-md px-2 py-1 text-center font-numeric text-sm font-bold",
                      STANDING_TONE[standing].pill,
                    )}
                  >
                    <span className="sr-only">{tMetrics("score")}: </span>
                    {company.score}
                    <StandingWords standing={standing} />
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}

      <Link
        href={companiesHref(phone)}
        data-action="see-all-companies"
        className="-mb-2 flex min-h-11 items-center justify-between border-t border-border text-[15px] font-semibold text-primary no-underline hover:text-accent-foreground"
      >
        {t("seeAll")}
        <ChevronRight aria-hidden="true" className="size-[18px]" />
      </Link>
    </section>
  );
}
