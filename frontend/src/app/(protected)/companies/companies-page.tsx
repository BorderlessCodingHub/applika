"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ChevronRight, ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";

import { ScoreBar, StandingWords } from "@/components/company/company-metrics";
import {
  companyHref,
  openedFromToday,
} from "@/components/company/company-reports-link";
import {
  CARD_RADIUS,
  CARD_SURFACE,
  STANDING_TONE,
  TILE_RADIUS,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { PhoneBackHref } from "@/components/layout/phone-shell";
import { Input } from "@/components/ui/input";
import { useCompaniesNamed } from "@/hooks/use-companies";
import { useTopCompanies } from "@/hooks/use-company-reports";
import { useIsPhone } from "@/hooks/use-is-phone";
import { useFormatNumber } from "@/i18n/format-number";
import {
  NEAR_AVERAGE,
  scoreStanding,
  type ScoreStanding,
} from "@/lib/company-metrics";
import { companyInitials } from "@/lib/phone-format";
import { cn } from "@/lib/utils";
import type { TopCompany } from "@/services/interfaces/i-company-service";

const MIN_LETTERS = 2;
const SHOWN = 30;
const WAIT_MS = 250;

/**
 * `/companies` (ADR-0032, open to every user since ADR-0033): the ten
 * companies with most applications, ranked, or a search by name; each opens
 * its page. At md and up the ranking sits beside what the Applika score
 * means and why some companies show no numbers.
 */
export function CompaniesPage() {
  const t = useTranslations("companySearch");
  const tShell = useTranslations("phone.shell");
  const isPhone = useIsPhone();
  const params = useSearchParams();
  const fromToday = openedFromToday(params);
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    const timer = setTimeout(
      () => setQuery(text.trim().toLowerCase()),
      WAIT_MS,
    );
    return () => clearTimeout(timer);
  }, [text]);

  const searching = query.length >= MIN_LETTERS;
  const results = useCompaniesNamed(query, searching);
  const top = useTopCompanies();
  const layout: CompanyLayout = isPhone ? "phone" : "desktop";
  // A private company has no page (ADR-0014).
  const found = (results.data ?? []).filter((c) => c.is_public !== false);
  const average = top.data?.[0]?.average_score ?? null;

  const list = !searching ? (
    top.data && top.data.length > 0 ? (
      <TopList companies={top.data} layout={layout} fromToday={fromToday} />
    ) : null
  ) : results.isError ? (
    <p role="alert" className="text-sm text-muted-foreground">
      {t("error")}
    </p>
  ) : results.data && found.length === 0 ? (
    <p role="status" className="text-sm text-muted-foreground">
      {t("empty")}
    </p>
  ) : (
    <>
      <FoundList
        companies={found.slice(0, SHOWN)}
        layout={layout}
        fromToday={fromToday}
      />
      {found.length > SHOWN ? (
        <p className="text-[13px] text-muted-foreground">
          {t("more", { count: SHOWN })}
        </p>
      ) : null}
    </>
  );

  return (
    <div
      data-slot={isPhone ? "phone-companies" : "companies-desktop"}
      className={cn("flex flex-col gap-4", isPhone && "ph-app px-5 pt-1 pb-10")}
    >
      {isPhone && fromToday ? (
        <PhoneBackHref href="/dashboard" label={tShell("today")} />
      ) : null}
      <div>
        <h1
          className={cn(
            "font-bold tracking-[-0.03em]",
            isPhone ? "text-[26px]" : "text-[32px]",
          )}
        >
          {t("title")}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("sub")}</p>
      </div>
      <Input
        type="search"
        aria-label={t("label")}
        placeholder={t("placeholder")}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className={cn("text-base", isPhone && "min-h-12")}
      />
      {!searching ? (
        <p className="text-[13px] text-muted-foreground">{t("hint")}</p>
      ) : null}
      {isPhone ? (
        list
      ) : (
        <div className="flex flex-wrap items-start gap-5">
          <div className="flex min-w-0 flex-[999_1_560px] flex-col gap-3">
            {list}
          </div>
          <aside className="flex min-w-0 flex-[1_1_300px] flex-col gap-4">
            {average !== null ? <ScoreExplainer average={average} /> : null}
            <section
              className={cn(
                "flex gap-3 border border-primary/20 bg-primary-muted px-5 py-4",
                CARD_RADIUS.desktop,
              )}
            >
              <ShieldCheck
                aria-hidden="true"
                className="mt-0.5 size-5 flex-none text-accent-foreground"
              />
              <div className="flex flex-col gap-1">
                <h2 className="text-sm font-semibold">{t("floorTitle")}</h2>
                <p className="text-[13px] leading-[1.5] text-muted-foreground">
                  {t("floorBody")}
                </p>
              </div>
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}

/** The ten with most applications, ranked: a row each, the score against the average. */
function TopList({
  companies,
  layout,
  fromToday,
}: {
  companies: TopCompany[];
  layout: CompanyLayout;
  /** The search was opened from Today: each company's page returns here. */
  fromToday: boolean;
}) {
  const t = useTranslations("companySearch");
  const tMetrics = useTranslations("companyMetrics");
  const formatNumber = useFormatNumber();
  const average = companies[0]?.average_score ?? 0;
  const desktop = layout === "desktop";
  const columns = "grid-cols-[32px_minmax(0,1fr)_110px_180px_18px]";
  const titleId = useId();

  return (
    <section
      aria-labelledby={titleId}
      className={cn(
        CARD_SURFACE[layout],
        desktop ? "py-2" : "flex flex-col p-0",
      )}
    >
      <div
        className={cn(
          "flex flex-wrap items-baseline justify-between gap-x-3",
          desktop ? "px-5 pt-3.5 pb-2.5" : "px-4 pt-4 pb-2",
        )}
      >
        <h2 id={titleId} className="text-base font-bold">
          {t("top")}
        </h2>
        <span className="text-xs text-muted-foreground">
          {t("average", { average })}
        </span>
      </div>
      {desktop ? (
        <div
          aria-hidden="true"
          className={cn(
            "grid items-center gap-3 border-b border-border px-5 py-2 text-[11px] font-semibold tracking-[0.06em] text-muted-foreground uppercase",
            columns,
          )}
        >
          <span>{t("colRank")}</span>
          <span>{t("colCompany")}</span>
          <span className="text-right">{t("colApplications")}</span>
          <span>{t("colScore")}</span>
          <span />
        </div>
      ) : null}
      <ol className="m-0 list-none p-0">
        {companies.map((company, index) => {
          const standing = scoreStanding(company.score, company.average_score);
          return (
            <li
              key={company.id}
              className="border-b border-border/60 last:border-b-0"
            >
              <Link
                href={companyHref(company.id, { fromToday })}
                className={cn(
                  "items-center gap-3 text-foreground no-underline hover:bg-muted/40 hover:text-foreground",
                  desktop
                    ? cn("grid min-h-14 px-5 py-2.5", columns)
                    : "flex min-h-[60px] px-4",
                )}
              >
                <span
                  aria-hidden="true"
                  className="w-4 flex-none font-numeric text-[13px] font-bold text-muted-foreground"
                >
                  {formatNumber(index + 1)}
                </span>
                <span className="flex min-w-0 flex-1 items-center gap-3">
                  <span
                    aria-hidden="true"
                    className={cn(
                      "flex size-9 flex-none items-center justify-center bg-primary-muted text-[13px] font-bold text-accent-foreground",
                      TILE_RADIUS[layout],
                    )}
                  >
                    {companyInitials(company.name)}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-[15px] font-semibold">
                      {company.name}
                    </span>
                    {desktop ? null : (
                      <span className="block text-xs text-muted-foreground">
                        {tMetrics("total", { count: company.applications })}
                      </span>
                    )}
                  </span>
                </span>
                {desktop ? (
                  <>
                    <span className="text-right font-numeric text-sm font-semibold">
                      <span className="sr-only">
                        {tMetrics("total", { count: company.applications })}
                      </span>
                      <span aria-hidden="true">
                        {formatNumber(company.applications)}
                      </span>
                    </span>
                    <span className="flex items-center gap-2.5">
                      <span className="w-7 font-numeric text-base font-bold">
                        <span className="sr-only">{tMetrics("score")}: </span>
                        {company.score}
                        <StandingWords standing={standing} />
                      </span>
                      <ScoreBar
                        score={company.score}
                        average={company.average_score}
                        className="flex-1"
                      />
                    </span>
                  </>
                ) : (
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
                )}
                <ChevronRight
                  aria-hidden="true"
                  className="size-[18px] flex-none text-muted-foreground"
                />
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** A search's matches: a row each, no numbers (the search API sends none). */
function FoundList({
  companies,
  layout,
  fromToday,
}: {
  companies: { id: string | number; name: string }[];
  layout: CompanyLayout;
  /** The search was opened from Today: each company's page returns here. */
  fromToday: boolean;
}) {
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {companies.map((company) => (
        <li key={company.id}>
          <Link
            href={companyHref(String(company.id), { fromToday })}
            className={cn(
              CARD_SURFACE[layout],
              "flex min-h-11 items-center gap-3 p-3 text-foreground no-underline hover:text-foreground",
            )}
          >
            <span
              aria-hidden="true"
              className={cn(
                "flex size-10 flex-none items-center justify-center bg-primary-muted text-sm font-bold text-accent-foreground",
                TILE_RADIUS[layout],
              )}
            >
              {companyInitials(company.name)}
            </span>
            <span className="min-w-0 flex-1 truncate text-[15px] font-semibold">
              {company.name}
            </span>
            <ChevronRight
              aria-hidden="true"
              className="size-[18px] flex-none text-muted-foreground"
            />
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** What the score measures, and its three bands around today's average. */
function ScoreExplainer({ average }: { average: number }) {
  const t = useTranslations("companySearch");
  // Kept inside 0..100: a band that falls outside it is not drawn.
  const low = Math.max(0, average - NEAR_AVERAGE);
  const high = Math.min(100, average + NEAR_AVERAGE);
  const bands: Array<{ key: ScoreStanding; text: string } | false> = [
    high < 100 && { key: "above", text: t("bandAbove", { from: high + 1 }) },
    { key: "near", text: t("bandNear", { from: low, to: high }) },
    low > 0 && { key: "below", text: t("bandBelow", { to: low - 1 }) },
  ];
  return (
    <section className={cn(CARD_SURFACE.desktop, "flex flex-col gap-2.5 p-5")}>
      <h2 className="text-[15px] font-bold">{t("scoreTitle")}</h2>
      <p className="text-[13px] leading-[1.5] text-muted-foreground">
        {t("scoreBody")}
      </p>
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-[13px]">
        {bands.map((band) =>
          band ? (
            <li key={band.key} className="flex items-center gap-2">
              {/* A legend swatch, as the Job platforms card's legend draws one. */}
              <span
                aria-hidden="true"
                className={cn(
                  "size-2.5 flex-none rounded-[3px]",
                  STANDING_TONE[band.key].mark,
                )}
              />
              {band.text}
            </li>
          ) : null,
        )}
      </ul>
    </section>
  );
}
