"use client";

import { useTranslations } from "next-intl";

import { CompanyHeader } from "@/components/company/company-header";
import { CompanyMetricsSection } from "@/components/company/company-metrics";
import { CompanyReports } from "@/components/company/company-reports";
import { PhoneBackHref, PhoneTopBarEnd } from "@/components/layout/phone-shell";
import { PhonePill } from "@/components/phone/phone-pill";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

const APPLICATIONS_HREF = "/applications";

/**
 * CompanyReports below md (R-014..R-018): the company's head and its
 * metrics and reports, under the shell's back bar: "Application" back to the
 * one the page was opened from (`?app=`), else "Companies", the search.
 */
export function CompanyScreen({
  profile,
  applicationId,
  beta,
}: {
  profile: CompanyProfile;
  applicationId: string | null;
  beta: boolean;
}) {
  const tFeatures = useTranslations("features");
  const tShell = useTranslations("phone.shell");
  return (
    <div
      data-slot="phone-company"
      data-company-id={profile.id}
      className="ph-app flex flex-col gap-5 px-5 pt-1 pb-10"
    >
      {applicationId ? (
        <PhoneBackHref
          href={`${APPLICATIONS_HREF}?focus=${encodeURIComponent(applicationId)}`}
          label={tShell("application")}
        />
      ) : null}
      {beta ? (
        <PhoneTopBarEnd>
          <PhonePill>{tFeatures("beta")}</PhonePill>
        </PhoneTopBarEnd>
      ) : null}
      <CompanyHeader name={profile.name} url={profile.url} layout="phone" />
      <CompanyMetricsSection companyId={profile.id} layout="phone" />
      <CompanyReports companyId={profile.id} profile={profile} layout="phone" />
    </div>
  );
}
