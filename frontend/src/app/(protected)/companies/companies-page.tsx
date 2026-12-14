"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";

import { companyHref } from "@/components/company/company-reports-link";
import { BetaBadge } from "@/components/features/beta-badge";
import { FeatureGate } from "@/components/features/feature-gate";
import { Input } from "@/components/ui/input";
import { useHasFeature } from "@/hooks/use-features";
import { useIsPhone } from "@/hooks/use-is-phone";
import { companyInitials } from "@/lib/phone-format";
import { cn } from "@/lib/utils";
import { services } from "@/services/services";

const MIN_LETTERS = 2;
const SHOWN = 30;
const WAIT_MS = 250;

/**
 * `/companies` (ADR-0032), behind `interview_reports`: the ten companies
 * with most applications, or a search by name; each opens its page.
 */
export function CompaniesPage() {
  return (
    <FeatureGate feature="interview_reports">
      <CompanySearch />
    </FeatureGate>
  );
}

function CompanySearch() {
  const t = useTranslations("companySearch");
  const beta = useHasFeature("interview_reports").stage === "beta";
  const isPhone = useIsPhone();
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
  const results = useQuery({
    queryKey: ["company-search", query],
    queryFn: () => services.companies.searchCompanies(query),
    enabled: searching,
  });
  const top = useQuery({
    queryKey: ["company", "top"],
    queryFn: () => services.companies.listTop(),
    staleTime: 0,
  });
  // A private company has no page (ADR-0014).
  const found = (results.data ?? []).filter((c) => c.is_public !== false);

  return (
    <div
      data-slot={isPhone ? "phone-companies" : "companies-desktop"}
      className={cn(
        "flex flex-col gap-4",
        isPhone ? "ph-app px-5 pt-1 pb-10" : "mx-auto max-w-[720px]",
      )}
    >
      <div>
        <div className="flex items-center gap-3">
          <h1
            className={cn(
              "font-bold tracking-[-0.03em]",
              isPhone ? "text-[26px]" : "text-[32px]",
            )}
          >
            {t("title")}
          </h1>
          {beta ? <BetaBadge /> : null}
        </div>
        <p className="mt-1 text-sm text-muted-foreground">{t("sub")}</p>
      </div>
      <Input
        type="search"
        aria-label={t("label")}
        placeholder={t("placeholder")}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="min-h-11 text-base"
      />
      {!searching ? (
        <>
          <p className="text-[13px] text-muted-foreground">{t("hint")}</p>
          {top.data && top.data.length > 0 ? (
            <>
              <h2 className="text-sm font-semibold">{t("top")}</h2>
              <CompanyList companies={top.data} />
            </>
          ) : null}
        </>
      ) : results.isError ? (
        <p role="alert" className="text-sm text-muted-foreground">
          {t("error")}
        </p>
      ) : results.data && found.length === 0 ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("empty")}
        </p>
      ) : (
        <CompanyList companies={found.slice(0, SHOWN)} />
      )}
      {searching && found.length > SHOWN ? (
        <p className="text-[13px] text-muted-foreground">
          {t("more", { count: SHOWN })}
        </p>
      ) : null}
    </div>
  );
}

function CompanyList({
  companies,
}: {
  companies: {
    id: string | number;
    name: string;
    applications?: number;
    score?: number;
  }[];
}) {
  const t = useTranslations("companyMetrics");
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {companies.map((company) => (
        <li key={company.id}>
          <Link
            href={companyHref(String(company.id))}
            className="flex min-h-11 items-center gap-3 rounded-[20px] bg-surface p-3 text-foreground no-underline shadow-card hover:text-foreground"
          >
            <span
              aria-hidden="true"
              className="flex size-10 flex-none items-center justify-center rounded-xl bg-primary-muted text-sm font-bold text-accent-foreground"
            >
              {companyInitials(company.name)}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[15px] font-semibold">
                {company.name}
              </span>
              {company.applications !== undefined ? (
                <span className="block text-[13px] text-muted-foreground">
                  {t("total", { count: company.applications })}
                </span>
              ) : null}
            </span>
            {company.score !== undefined ? (
              <span className="flex-none text-right">
                <span className="block font-numeric text-lg leading-none font-bold text-primary">
                  {company.score}
                </span>
                <span className="block text-[11px] text-muted-foreground">
                  {t("score")}
                </span>
              </span>
            ) : null}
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
