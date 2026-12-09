"use client";

import { useTranslations } from "next-intl";

import { CompanyHeader } from "@/components/company/company-header";
import { CompanyReports } from "@/components/company/company-reports";
import { PhoneBackHref, PhoneTopBarEnd } from "@/components/layout/phone-shell";
import { PhonePill } from "@/components/phone/phone-pill";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

const APPLICATIONS_HREF = "/applications";

/**
 * CompanyReports below md (R-014..R-018): the company's head and its
 * reports section, under the shell's back bar "Application", which returns
 * to the application the page was opened from (`?app=`), else the
 * Pipeline. The board's metrics card is not drawn (PRD 0024 Q1).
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
  return (
    <div
      data-slot="phone-company"
      data-company-id={profile.id}
      className="ph-app flex flex-col gap-5 px-5 pt-1 pb-10"
    >
      {applicationId ? (
        <PhoneBackHref
          href={`${APPLICATIONS_HREF}?focus=${encodeURIComponent(applicationId)}`}
        />
      ) : null}
      {beta ? (
        <PhoneTopBarEnd>
          <PhonePill>{tFeatures("beta")}</PhonePill>
        </PhoneTopBarEnd>
      ) : null}
      <CompanyHeader name={profile.name} url={profile.url} layout="phone" />
      <CompanyReports companyId={profile.id} profile={profile} layout="phone" />
    </div>
  );
}
