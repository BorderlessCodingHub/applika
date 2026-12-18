"use client";

import Link from "next/link";
import { ChevronRight, MessageCircle } from "lucide-react";
import { useTranslations } from "next-intl";

import {
  CARD_SURFACE,
  TILE_RADIUS,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { useCompanyProfile } from "@/hooks/use-company-reports";
import { cn } from "@/lib/utils";

/** `?from=today`: opened, below md, from Today's Companies card. */
const FROM_TODAY = "today";

/**
 * The company search; `fromToday` when Today's Companies card opens it, so
 * its back bar returns to Today, not to the Account hub.
 */
export function companiesHref(fromToday = false): string {
  return fromToday ? `/companies?from=${FROM_TODAY}` : "/companies";
}

/** Whether the address says it was reached from Today's Companies card. */
export function openedFromToday(params: {
  get(name: string): string | null;
}): boolean {
  return params.get("from") === FROM_TODAY;
}

/**
 * The company page of `companyId`, opened from `applicationId`, or from the
 * search Today opened (`fromToday`: the page's back bar then returns to
 * that search, which returns to Today).
 */
export function companyHref(
  companyId: string,
  from: { applicationId?: string; fromToday?: boolean } = {},
): string {
  const query = new URLSearchParams({ id: companyId });
  if (from.applicationId) query.set("app", from.applicationId);
  if (from.fromToday) query.set("from", FROM_TODAY);
  return `/companies/view?${query.toString()}`;
}

/**
 * The application's company row (AppTimeline, DeskApp; R-014): a link to
 * the company's page, saying how many reports it holds only above the
 * report floor, and "Not enough reports yet" below it. Nothing without a
 * company, or for a private one (the page answers 404): its reports are
 * kept and show once it is public.
 */
export function CompanyReportsLink({
  companyId,
  applicationId,
  layout,
  className,
}: {
  companyId: string | null;
  applicationId?: string;
  /** The tree it sits in: the desktop row expansion, or the Application board. */
  layout: CompanyLayout;
  className?: string;
}) {
  if (!companyId) return null;
  return (
    <CompanyReportsLinkData
      companyId={companyId}
      applicationId={applicationId}
      layout={layout}
      className={className}
    />
  );
}

function CompanyReportsLinkData({
  companyId,
  applicationId,
  layout,
  className,
}: {
  companyId: string;
  applicationId?: string;
  layout: CompanyLayout;
  className?: string;
}) {
  const t = useTranslations("companyPage");
  const profile = useCompanyProfile(companyId);
  if (!profile.data) return null;
  const company = profile.data.name;

  return (
    <Link
      href={companyHref(companyId, { applicationId })}
      data-slot="company-reports-link"
      data-enough={profile.data.enough_reports}
      className={cn(
        "flex min-h-11 items-center gap-3 p-4 text-foreground no-underline hover:text-foreground",
        CARD_SURFACE[layout],
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "flex size-10 flex-none items-center justify-center bg-primary-muted text-accent-foreground",
          TILE_RADIUS[layout],
        )}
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
