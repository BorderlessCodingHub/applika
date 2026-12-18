"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import {
  CARD_SURFACE,
  INSET_SURFACE,
  type CompanyLayout,
} from "@/components/company/surfaces";
import { LinkButton } from "@/components/ui/button";
import { useApplicationById } from "@/hooks/use-applications";
import { parseDayKey } from "@/lib/phone-format";
import { cn } from "@/lib/utils";

/**
 * The application the company page was opened from (`?app=`): its role and
 * when it was sent, and the way back to it. Nothing until it is found in
 * the current cycle (an archived one's page has the trail back only).
 */
export function YourApplication({
  applicationId,
  layout,
  className,
}: {
  applicationId: string;
  layout: CompanyLayout;
  className?: string;
}) {
  const t = useTranslations("companyPage");
  const format = useFormatter();
  const [now] = useState(() => new Date());
  const { application } = useApplicationById(applicationId);
  if (!application) return null;

  const href = `/applications?focus=${encodeURIComponent(application.id)}`;
  const sent = parseDayKey(application.application_date);
  // As the Application board says a day: "Oct 18", with the year only
  // when it is not this one.
  const applied = t("applied", {
    date: format.dateTime(sent, {
      month: "short",
      day: "numeric",
      ...(sent.getFullYear() === now.getFullYear()
        ? {}
        : { year: "numeric" as const }),
    }),
  });
  const words = (
    <span className="min-w-0 flex-1">
      <span className="block text-[11px] font-semibold tracking-[0.06em] text-muted-foreground uppercase">
        {t("yourApplication")}
      </span>
      <span className="block truncate text-sm font-semibold">
        {application.role}
      </span>
      {layout === "desktop" ? (
        <span className="block text-xs text-muted-foreground">{applied}</span>
      ) : null}
    </span>
  );

  return layout === "desktop" ? (
    <div
      data-slot="company-your-application"
      className={cn(
        "flex min-w-[240px] flex-[0_1_300px] items-center gap-3 px-3.5 py-3",
        INSET_SURFACE,
        className,
      )}
    >
      {words}
      <LinkButton
        href={href}
        size="sm"
        aria-label={`${t("openApplication")}: ${application.role}`}
        className="flex-none no-underline"
      >
        {t("openApplication")}
      </LinkButton>
    </div>
  ) : (
    // The phone board's card, as the company row on the Application board.
    <Link
      href={href}
      data-slot="company-your-application"
      className={cn(
        CARD_SURFACE.phone,
        "flex min-h-[52px] items-center gap-2.5 py-3 text-foreground no-underline hover:text-foreground",
        className,
      )}
    >
      {words}
      <ChevronRight
        aria-hidden="true"
        className="size-[18px] flex-none text-muted-foreground"
      />
    </Link>
  );
}
