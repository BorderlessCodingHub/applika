"use client";

import { useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";
import { DEFAULT_INTERVIEW_TYPE } from "@/components/timeline/timeline-options";
import { type InterviewType } from "@/components/timeline/timeline-types";
import { useInterviewTypeCatalog } from "@/hooks/use-interview-types";
import { interviewTypeName } from "@/lib/interview-type-label";
import { cn } from "@/lib/utils";

interface InterviewTypeBadgeProps {
  /** The interview type; `null`/absent reads as `unknown`. */
  type?: InterviewType | null;
  className?: string;
}

/**
 * Neutral filled pill naming an interview's type, set beside the `Interview`
 * `EventTypeBadge`: the managed type's name in the user's language, an
 * archived one included (ADR-0029). Re-renders when the catalog changes.
 */
export function InterviewTypeBadge({
  type,
  className,
}: InterviewTypeBadgeProps) {
  const t = useTranslations("timeline.form");
  useInterviewTypeCatalog();
  return (
    <Badge
      variant="secondary"
      className={cn("px-2.5 font-semibold", className)}
    >
      <span className="sr-only">{t("interviewType")}: </span>
      {interviewTypeName(type ?? DEFAULT_INTERVIEW_TYPE)}
    </Badge>
  );
}
