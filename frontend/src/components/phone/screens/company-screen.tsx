"use client";

import { useRef, useState } from "react";
import { Tabs } from "radix-ui";
import { useTranslations } from "next-intl";

import { CompanyHeader } from "@/components/company/company-header";
import {
  CompanyBasis,
  CompanyMetricsDetails,
  CompanySummary,
} from "@/components/company/company-metrics";
import { CompanyReports } from "@/components/company/company-reports";
import { companiesHref } from "@/components/company/company-reports-link";
import { YourApplication } from "@/components/company/your-application";
import { PhoneBackHref } from "@/components/layout/phone-shell";
import { cn } from "@/lib/utils";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";

const APPLICATIONS_HREF = "/applications";

type Section = "overview" | "reports";

/**
 * CompanyReports below md (R-014..R-018): the company's head, the
 * application it was opened from, and two tabs instead of one long scroll:
 * Overview (the score, the rates, how far applications get, the roles) and
 * Reports. Both panels stay mounted (the other one `hidden`), so a stage
 * filter and the pages read survive a switch. The shell's back bar says
 * "Application" back to the one the page was opened from (`?app=`), else
 * "Companies", the search (the one Today opened, `?from=today`, when the
 * page came from it).
 */
export function CompanyScreen({
  profile,
  applicationId,
  fromToday = false,
}: {
  profile: CompanyProfile;
  applicationId: string | null;
  /** Opened from the search Today's Companies card opened. */
  fromToday?: boolean;
}) {
  const t = useTranslations("companyPage");
  const tShell = useTranslations("phone.shell");
  const [section, setSection] = useState<Section>("overview");
  const reportsTab = useRef<HTMLButtonElement>(null);
  const tabs: { value: Section; label: string }[] = [
    { value: "overview", label: t("tabOverview") },
    {
      value: "reports",
      label: profile.enough_reports
        ? t("tabReportsCount", { count: profile.report_count })
        : t("tabReports"),
    },
  ];

  return (
    <div
      data-slot="phone-company"
      data-company-id={profile.id}
      className="ph-app flex flex-col gap-4 px-5 pt-1 pb-10"
    >
      {applicationId ? (
        <PhoneBackHref
          href={`${APPLICATIONS_HREF}?focus=${encodeURIComponent(applicationId)}`}
          label={tShell("application")}
        />
      ) : fromToday ? (
        <PhoneBackHref href={companiesHref(true)} />
      ) : null}
      <CompanyHeader
        name={profile.name}
        url={profile.url}
        layout="phone"
        meta={<CompanyBasis companyId={profile.id} />}
      />
      {applicationId ? (
        <YourApplication applicationId={applicationId} layout="phone" />
      ) : null}
      <Tabs.Root
        value={section}
        onValueChange={(next) => setSection(next as Section)}
        className="flex flex-col gap-4"
      >
        <Tabs.List
          aria-label={t("tabsLabel")}
          data-slot="company-tabs"
          className="ph-seg grid-cols-2"
        >
          {tabs.map((tab) => (
            <Tabs.Trigger
              key={tab.value}
              ref={tab.value === "reports" ? reportsTab : undefined}
              value={tab.value}
              className={cn(tab.value === section && "ph-on")}
            >
              <span className="max-w-full truncate">{tab.label}</span>
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        <Tabs.Content
          value="overview"
          forceMount
          hidden={section !== "overview"}
          data-slot="company-overview"
          className="flex flex-col gap-4 outline-none"
        >
          <CompanySummary companyId={profile.id} layout="phone" />
          <CompanyMetricsDetails companyId={profile.id} layout="phone" />
          <button
            type="button"
            data-action="read-reports"
            onClick={() => {
              setSection("reports");
              // The button's panel hides: focus goes to the Reports tab,
              // never to the page's body.
              reportsTab.current?.focus();
            }}
            className="ph-btn ph-pri"
          >
            {t("readReports")}
          </button>
        </Tabs.Content>
        <Tabs.Content
          value="reports"
          forceMount
          hidden={section !== "reports"}
          className="outline-none"
        >
          <CompanyReports
            companyId={profile.id}
            profile={profile}
            layout="phone"
          />
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
