"use client";

import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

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
  layout: "phone" | "desktop";
  className?: string;
}) {
  const t = useTranslations("companyPage");
  const format = useFormatter();
  const { application } = useApplicationById(applicationId);
  if (!application) return null;

  const href = `/applications?focus=${encodeURIComponent(application.id)}`;
  const applied = t("applied", {
    date: format.dateTime(parseDayKey(application.application_date), {
      day: "numeric",
      month: "short",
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
        "flex min-w-[240px] flex-[0_1_300px] items-center gap-3 rounded-[14px] border border-border bg-background px-3.5 py-3",
        className,
      )}
    >
      {words}
      <Link
        href={href}
        aria-label={`${t("openApplication")}: ${application.role}`}
        className="flex-none rounded-[10px] bg-primary px-3 py-2 text-[13px] font-semibold text-primary-foreground no-underline hover:bg-primary/90 hover:text-primary-foreground"
      >
        {t("openApplication")}
      </Link>
    </div>
  ) : (
    <Link
      href={href}
      data-slot="company-your-application"
      className={cn(
        "flex min-h-[52px] items-center gap-2.5 rounded-[14px] border border-border bg-surface px-3 py-2 text-foreground no-underline hover:text-foreground",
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
