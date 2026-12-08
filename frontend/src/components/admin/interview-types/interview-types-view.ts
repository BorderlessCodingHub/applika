/**
 * The pure rules both widths of the Interview types admin tab draw from
 * (ADR-0029; boards AdminTypes, AdminStages and their desktop twins).
 */

import type {
  AdminInterviewType,
  AdminReportStageType,
} from "@/services/types/admin";

/** The pill: System, Archived, New (nothing uses it yet), else Active. */
export type RowStatus = "system" | "archived" | "new" | "active";

/** A row's one action besides Edit: none for a system row. */
export type RowAction = "archive" | "restore" | "delete" | null;

export function typeStatus(row: AdminInterviewType): RowStatus {
  if (row.is_system) return "system";
  if (row.archived) return "archived";
  return row.deletable ? "new" : "active";
}

/**
 * Restore an archived type; Delete one nothing uses (never `unknown` or
 * a seed, the API says so in `deletable`); else Archive (R-024).
 */
export function typeAction(row: AdminInterviewType): RowAction {
  if (row.is_system) return null;
  if (row.archived) return "restore";
  return row.deletable ? "delete" : "archive";
}

export function stageStatus(row: AdminReportStageType): RowStatus {
  if (row.is_system) return "system";
  return row.archived ? "archived" : "active";
}

/**
 * The board's rule (DeskAdminStages): Restore an archived one; Delete one
 * nothing has used; else Archive, locked while an interview type
 * pre-fills it (ADM-1022: remap first). Other has none (R-023).
 */
export function stageAction(row: AdminReportStageType): RowAction {
  if (row.is_system) return null;
  if (row.archived) return "restore";
  return row.deletable ? "delete" : "archive";
}

/** The first three topics in `locale` and how many more there are. */
export function topicsPreview(
  row: AdminReportStageType,
  locale: "en" | "pt-BR",
): { shown: string[]; more: number } {
  const labels = row.topics.map((topic) =>
    locale === "pt-BR" ? topic.label_pt_br : topic.label_en,
  );
  return { shown: labels.slice(0, 3), more: Math.max(0, labels.length - 3) };
}

type Say = (key: string, values: Record<string, string | number>) => string;

/**
 * "Pre-filled by Technical, Pair programming · 63 reports", or "Not
 * pre-filled by any interview type · 3 reports".
 */
export function usedByWords(
  row: AdminReportStageType,
  typeNames: ReadonlyMap<string, string>,
  say: Say,
): string {
  if (row.pre_filled_by.length === 0) {
    return say("stages.notUsed", { reports: row.reports });
  }
  const names = row.pre_filled_by
    .map((key) => typeNames.get(key) ?? key)
    .join(", ");
  return say("stages.usedBy", { names, reports: row.reports });
}
