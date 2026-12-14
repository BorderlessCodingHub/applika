"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { CompanyHeader } from "@/components/company/company-header";
import { CompanyMetricsSection } from "@/components/company/company-metrics";
import { CompanyReports } from "@/components/company/company-reports";
import { BetaBadge } from "@/components/features/beta-badge";
import { FeatureGate } from "@/components/features/feature-gate";
import { NotFoundMessage } from "@/components/layout/not-found-message";
import { CompanyScreen } from "@/components/phone/screens/company-screen";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCompanyProfile } from "@/hooks/use-company-reports";
import { useHasFeature } from "@/hooks/use-features";
import { useIsPhone } from "@/hooks/use-is-phone";
import { apiStatus } from "@/hooks/use-jobs";
import { errorWords } from "@/lib/api-error-message";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

/**
 * `/companies/view?id=` (R-014..R-018), behind `interview_reports`: a public
 * company's name, its metrics and its reports section. Below md the CompanyReports
 * board, at md and up DeskCompany; a private or unknown company reads like
 * a mistyped address.
 */
export function CompanyViewPage() {
  return (
    <FeatureGate feature="interview_reports">
      <CompanyView />
    </FeatureGate>
  );
}

/** Mounted only with the feature, so the requests never go out without it. */
function CompanyView() {
  const t = useTranslations("companyPage");
  const params = useSearchParams();
  const companyId = params.get("id")?.trim() || null;
  const applicationId = params.get("app")?.trim() || null;
  const profile = useCompanyProfile(companyId);
  const beta = useHasFeature("interview_reports").stage === "beta";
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
    return (
      <div
        role="status"
        aria-label={t("loading")}
        className="flex flex-col gap-4 px-5 py-6"
      >
        <Skeleton className="h-16 w-64 rounded-[20px]" />
        <Skeleton className="h-40 rounded-[20px]" />
      </div>
    );
  }

  return isPhone ? (
    <CompanyScreen
      profile={profile.data}
      applicationId={applicationId}
      beta={beta}
    />
  ) : (
    <CompanyDesktop
      profile={profile.data}
      applicationId={applicationId}
      beta={beta}
    />
  );
}

/** DeskCompany at md and up: the trail back, the head, the reports. */
function CompanyDesktop({
  profile,
  applicationId,
  beta,
}: {
  profile: CompanyProfile;
  applicationId: string | null;
  beta: boolean;
}) {
  const t = useTranslations("companyPage");
  const tNav = useTranslations("nav");
  const back = applicationId
    ? `/applications?focus=${encodeURIComponent(applicationId)}`
    : "/companies";

  return (
    <div
      data-slot="company-desktop"
      data-company-id={profile.id}
      className="mx-auto flex max-w-[1120px] flex-col gap-6"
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
      <div className="flex flex-wrap items-center gap-3">
        <CompanyHeader name={profile.name} url={profile.url} layout="desktop" />
        {beta ? <BetaBadge /> : null}
      </div>
      <CompanyMetricsSection companyId={profile.id} layout="desktop" />
      <CompanyReports
        companyId={profile.id}
        profile={profile}
        layout="desktop"
      />
    </div>
  );
}
