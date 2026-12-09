"use client";

import Link from "next/link";
import { ChevronRight, MessageCircle } from "lucide-react";
import { useTranslations } from "next-intl";

import { useCompanyProfile } from "@/hooks/use-company-reports";
import { useHasFeature } from "@/hooks/use-features";
import { cn } from "@/lib/utils";

/** The company page of `companyId`, opened from `applicationId`. */
export function companyHref(companyId: string, applicationId?: string): string {
  const query = new URLSearchParams({ id: companyId });
  if (applicationId) query.set("app", applicationId);
  return `/companies/view?${query.toString()}`;
}

/**
 * The application's company row (AppTimeline, DeskApp; R-014): a link to
 * the company's page, saying how many reports it holds only above the
 * report floor, and "Not enough reports yet" below it. Nothing without
 * `interview_reports`, without a company, or for a private one (the page
 * answers 404): its reports are kept and show once it is public.
 */
export function CompanyReportsLink({
  companyId,
  applicationId,
  className,
}: {
  companyId: string | null;
  applicationId?: string;
  className?: string;
}) {
  const { has } = useHasFeature("interview_reports");
  if (!has || !companyId) return null;
  return (
    <CompanyReportsLinkData
      companyId={companyId}
      applicationId={applicationId}
      className={className}
    />
  );
}

function CompanyReportsLinkData({
  companyId,
  applicationId,
  className,
}: {
  companyId: string;
  applicationId?: string;
  className?: string;
}) {
  const t = useTranslations("companyPage");
  const profile = useCompanyProfile(companyId);
  if (!profile.data) return null;
  const company = profile.data.name;

  return (
    <Link
      href={companyHref(companyId, applicationId)}
      data-slot="company-reports-link"
      data-enough={profile.data.enough_reports}
      className={cn(
        "flex min-h-11 items-center gap-3 rounded-[20px] bg-surface p-4 text-foreground no-underline shadow-card hover:text-foreground",
        className,
      )}
    >
      <span
        aria-hidden="true"
        className="flex size-10 flex-none items-center justify-center rounded-xl bg-primary-muted text-accent-foreground"
      >
        <MessageCircle className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[15px] font-semibold">
          {profile.data.enough_reports
            ? t("linkCount", { count: profile.data.report_count })
            : t("notEnoughReports")}
        </span>
        <span className="block truncate text-[13px] text-muted-foreground">
          {profile.data.enough_reports
            ? t("linkFrom", { company })
            : t("linkPage", { company })}
        </span>
      </span>
      <ChevronRight
        aria-hidden="true"
        className="size-[18px] flex-none text-muted-foreground"
      />
    </Link>
  );
}
