import type {
  CompanyOutcomes,
  CompanyStageSummary,
  CompanyTopicCount,
  PublishedReport,
} from "@/services/interfaces/i-company-service";
import type { ReportStageTypeRow } from "@/services/types/timeline";

/** The filter that lists the offer and denied reports (R-017). */
export const OUTCOMES_FILTER = "outcomes";
/** Other is always last (ADR-0029). */
export const OTHER_STAGE = "other";

export interface StageFilter {
  /** `null` is All. */
  key: string | null;
  name_en?: string;
  name_pt_br?: string;
}

/**
 * The company page's filter chips (R-017): All, every active report stage
 * type in the admins' order (Other last), any archived one the summary
 * still holds reports under, then Outcomes. A stage with no report yet
 * keeps its chip: it says "No reports for this stage yet.".
 */
export function stageFilters(
  active: readonly ReportStageTypeRow[],
  summary: readonly CompanyStageSummary[],
): StageFilter[] {
  const rows: StageFilter[] = active
    .filter((row) => row.key !== OTHER_STAGE)
    .map((row) => ({
      key: row.key,
      name_en: row.name_en,
      name_pt_br: row.name_pt_br,
    }));
  for (const stage of summary) {
    if (
      stage.stage_type !== OTHER_STAGE &&
      !rows.some((row) => row.key === stage.stage_type)
    ) {
      rows.push({
        key: stage.stage_type,
        name_en: stage.name_en,
        name_pt_br: stage.name_pt_br,
      });
    }
  }
  const other =
    active.find((row) => row.key === OTHER_STAGE) ??
    summary.find((stage) => stage.stage_type === OTHER_STAGE);
  if (other) {
    rows.push({
      key: OTHER_STAGE,
      name_en: other.name_en,
      name_pt_br: other.name_pt_br,
    });
  }
  return [{ key: null }, ...rows, { key: OUTCOMES_FILTER }];
}

/** A name in the user's language. */
export function localName(
  row: { name_en?: string | null; name_pt_br?: string | null },
  locale: string,
): string {
  return (locale === "pt-BR" ? row.name_pt_br : row.name_en) ?? "";
}

/** A topic in the user's language: a matched suggestion by its own label. */
export function topicLabel(topic: CompanyTopicCount, locale: string): string {
  const suggested = locale === "pt-BR" ? topic.label_pt_br : topic.label_en;
  return suggested ?? topic.label;
}

/**
 * The stage a report shows: an interview's stage (an Other stage by the
 * name it was given), or `null` for an offer or a denial (the caller names
 * the kind).
 */
export function reportStageName(
  report: PublishedReport,
  locale: string,
): string | null {
  if (report.kind !== "interview") return null;
  if (report.stage_type === OTHER_STAGE && report.stage_name) {
    return report.stage_name;
  }
  return (
    (locale === "pt-BR"
      ? report.stage_type_name_pt_br
      : report.stage_type_name_en) ??
    report.stage_name ??
    null
  );
}

/** "How it ended" (R-017): denials, with specific feedback and no answer, and offers. */
export function endedCounts(outcomes: CompanyOutcomes): {
  denied: number;
  specific: number;
  noAnswer: number;
  offers: number;
} {
  const sum = (values: Record<string, number>) =>
    Object.values(values).reduce((total, n) => total + n, 0);
  return {
    denied: sum(outcomes.denied_how),
    specific: outcomes.feedback.specific ?? 0,
    noAnswer: outcomes.denied_how.no_answer ?? 0,
    offers: sum(outcomes.offer_how),
  };
}

/** `YYYY-MM` at local midnight on its first day (never a UTC instant). */
export function monthDate(month: string): Date {
  const [year, value] = month.split("-").map(Number);
  return new Date(year, (value || 1) - 1, 1);
}
