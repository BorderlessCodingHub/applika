"use client";

import type { ReactNode } from "react";
import { useTranslations } from "next-intl";

import { companyInitials } from "@/lib/phone-format";
import { cn } from "@/lib/utils";

function host(url: string): string | null {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return null;
  }
}

/**
 * The company page's head (CompanyReports, DeskCompany): its initials, its
 * name, its address and, under them, `meta` (what the numbers rest on).
 */
export function CompanyHeader({
  name,
  url,
  layout,
  meta,
}: {
  name: string;
  url: string;
  layout: "phone" | "desktop";
  meta?: ReactNode;
}) {
  const t = useTranslations("companyPage");
  const desktop = layout === "desktop";
  const site = host(url);

  return (
    <div data-slot="company-head" className="flex min-w-0 items-center gap-3.5">
      <span
        aria-hidden="true"
        className={cn(
          "flex flex-none items-center justify-center bg-primary-muted font-bold text-accent-foreground",
          desktop
            ? "size-16 rounded-[20px] text-xl"
            : "size-14 rounded-[18px] text-lg",
        )}
      >
        {companyInitials(name)}
      </span>
      <div className="min-w-0">
        <h1
          className={cn(
            "leading-[1.1] font-bold tracking-[-0.03em] break-words",
            desktop ? "text-[32px]" : "text-[26px]",
          )}
        >
          {name}
        </h1>
        {site ? (
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`${t("visit")}: ${site}`}
            className="mt-1 inline-block max-w-full truncate text-[13px] text-primary hover:text-accent-foreground max-md:mt-0 max-md:flex max-md:min-h-11 max-md:items-center"
          >
            {site}
          </a>
        ) : null}
        {meta}
      </div>
    </div>
  );
}
