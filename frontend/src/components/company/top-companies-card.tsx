"use client";

import { useId, useState } from "react";
import Link from "next/link";
import { Building2, ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";

import { companyHref } from "@/components/company/company-reports-link";
import {
  STANDING_PILL,
  scoreStanding,
} from "@/components/company/company-metrics";
import { CARD_SURFACE, TILE_RADIUS } from "@/components/company/surfaces";
import { Skeleton } from "@/components/ui/skeleton";
import { useTopCompanies } from "@/hooks/use-company-reports";
import { companyInitials } from "@/lib/phone-format";
import { cn } from "@/lib/utils";
import type { TopCompany } from "@/services/interfaces/i-company-service";

/** The card shows this many of the top ten. */
export const TOP_COMPANIES_SHOWN = 3;

/**
 * `count` of `rows`, drawn without repeats by `seed` (0 ≤ seed < 1): the
 * same seed draws the same ones, so a re-render keeps the card still and
 * a new visit draws again.
 */
export function drawCompanies<T>(
  rows: readonly T[],
  seed: number,
  count = TOP_COMPANIES_SHOWN,
): T[] {
  // mulberry32: a small seeded generator, enough to shuffle ten rows.
  let state = Math.floor(seed * 2 ** 32);
  const next = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const pool = [...rows];
  const drawn: T[] = [];
  while (drawn.length < count && pool.length > 0) {
    drawn.push(pool.splice(Math.floor(next() * pool.length), 1)[0]);
  }
  return drawn;
}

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
  layout: "phone" | "desktop";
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
          {picked.map((company) => (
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
                    STANDING_PILL[
                      scoreStanding(company.score, company.average_score)
                    ],
                  )}
                >
                  <span className="sr-only">{tMetrics("score")}: </span>
                  {company.score}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}

      <Link
        href={phone ? "/companies?from=today" : "/companies"}
        data-action="see-all-companies"
        className="-mb-2 flex min-h-11 items-center justify-between border-t border-border text-[15px] font-semibold text-primary no-underline hover:text-accent-foreground"
      >
        {t("seeAll")}
        <ChevronRight aria-hidden="true" className="size-[18px]" />
      </Link>
    </section>
  );
}
