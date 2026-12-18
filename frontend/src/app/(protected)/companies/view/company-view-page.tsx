"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { CompanyHeader } from "@/components/company/company-header";
import {
  CompanyBasis,
  CompanyMetricsDetails,
  CompanySummary,
} from "@/components/company/company-metrics";
import { CompanyReports } from "@/components/company/company-reports";
import {
  companiesHref,
  openedFromToday,
} from "@/components/company/company-reports-link";
import {
  CARD_RADIUS,
  CARD_SURFACE,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { YourApplication } from "@/components/company/your-application";
import { NotFoundMessage } from "@/components/layout/not-found-message";
import { CompanyScreen } from "@/components/phone/screens/company-screen";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCompanyProfile } from "@/hooks/use-company-reports";
import { useIsPhone } from "@/hooks/use-is-phone";
import { apiStatus } from "@/hooks/use-jobs";
import { errorWords } from "@/lib/api-error-message";
import { cn } from "@/lib/utils";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

/**
 * `/companies/view?id=` (R-014..R-018, ADR-0033: open to every user): a
 * public company's name, its metrics and its reports section. Below md the
 * CompanyReports board, at md and up DeskCompany; a private or unknown
 * company reads like a mistyped address.
 */
export function CompanyViewPage() {
  const t = useTranslations("companyPage");
  const params = useSearchParams();
  const companyId = params.get("id")?.trim() || null;
  const applicationId = params.get("app")?.trim() || null;
  const fromToday = openedFromToday(params);
  const profile = useCompanyProfile(companyId);
  const isPhone = useIsPhone();

  // 404: private or unknown; 422: not an id at all (`?id=abc`). Either is
  // an address that leads nowhere, not a load to try again.
  const status = apiStatus(profile.error);
  if (!companyId || status === 404 || status === 422) {
    return <NotFoundMessage variant="shell" />;
  }
  // A re-read that fails (a chip tap, a flag) keeps the page it already
  // shows: only a first read that fails takes the whole page.
  if (profile.isError && !profile.data) {
    return (
      <div
        role="alert"
        className="mx-auto flex max-w-[560px] flex-col items-start gap-3 px-5 py-10"
      >
        <p className="text-base font-semibold">{t("loadError")}</p>
        <p className="text-sm text-muted-foreground">
          {errorWords(profile.error)}
        </p>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => void profile.refetch()}
        >
          {t("retry")}
        </Button>
      </div>
    );
  }
  if (!profile.data) {
    const layout: CompanyLayout = isPhone ? "phone" : "desktop";
    return (
      <div
        role="status"
        aria-label={t("loading")}
        className="flex flex-col gap-4 px-5 py-6"
      >
        <Skeleton className={cn("h-16 w-64", CARD_RADIUS[layout])} />
        <Skeleton className={cn("h-40", CARD_RADIUS[layout])} />
      </div>
    );
  }

  return isPhone ? (
    <CompanyScreen
      profile={profile.data}
      applicationId={applicationId}
      fromToday={fromToday}
    />
  ) : (
    <CompanyDesktop profile={profile.data} applicationId={applicationId} />
  );
}

/**
 * DeskCompany at md and up: the trail back; the head with what the numbers
 * rest on and the application it was opened from; the summary row; then the
 * reports in the wide column beside the company's own numbers.
 */
function CompanyDesktop({
  profile,
  applicationId,
}: {
  profile: CompanyProfile;
  applicationId: string | null;
}) {
  const t = useTranslations("companyPage");
  const tNav = useTranslations("nav");
  const back = applicationId
    ? `/applications?focus=${encodeURIComponent(applicationId)}`
    : companiesHref();

  return (
    <div
      data-slot="company-desktop"
      data-company-id={profile.id}
      className="flex flex-col gap-5"
    >
      <p className="text-[13px] text-muted-foreground">
        <Link href={back} className="text-primary hover:text-accent-foreground">
          {applicationId ? t("crumbApplications") : tNav("companies")}
        </Link>
        <span aria-hidden="true">{" › "}</span>
        {profile.name}
        <span aria-hidden="true">{" › "}</span>
        {t("crumbCompany")}
      </p>
      <div
        className={cn(
          "flex flex-wrap items-center gap-5 p-6",
          CARD_SURFACE.desktop,
        )}
      >
        <div className="min-w-0 flex-[1_1_320px]">
          <CompanyHeader
            name={profile.name}
            url={profile.url}
            layout="desktop"
            meta={<CompanyBasis companyId={profile.id} className="mt-1" />}
          />
        </div>
        {applicationId ? (
          <YourApplication applicationId={applicationId} layout="desktop" />
        ) : null}
      </div>
      <CompanySummary companyId={profile.id} layout="desktop" />
      <div className="flex flex-wrap items-start gap-5">
        <div className="flex min-w-0 flex-[999_1_560px] flex-col">
          <CompanyReports
            companyId={profile.id}
            profile={profile}
            layout="desktop"
          />
        </div>
        <aside className="flex min-w-0 flex-[1_1_300px] flex-col gap-4 empty:hidden">
          <CompanyMetricsDetails companyId={profile.id} layout="desktop" />
        </aside>
      </div>
    </div>
  );
}
