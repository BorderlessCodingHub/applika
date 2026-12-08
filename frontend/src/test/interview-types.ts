import type { InterviewTypeRow } from "@/services/types/timeline";

/**
 * The seven interview types as the backend seeds them (revision
 * `8064c71d218a`, ADR-0029): `GET /interview-types` on a fresh database.
 * `src/test/setup.ts` loads them into the catalog before every test, as the
 * signed-in shell does in the app.
 */
export const SEED_INTERVIEW_TYPE_ROWS: readonly InterviewTypeRow[] = [
  ["unknown", "Unknown", "Desconhecida", true, "other"],
  [
    "initial_screening",
    "Initial screening",
    "Triagem inicial",
    false,
    "screening",
  ],
  ["technical", "Technical", "Técnica", false, "technical"],
  ["cultural", "Cultural", "Cultural", false, "cultural"],
  ["hiring_manager", "Hiring manager", "Gestor da vaga", false, "manager"],
  ["take_home", "Take-home", "Desafio para casa", false, "take_home"],
  ["final", "Final", "Final", false, "final"],
].map(([key, name_en, name_pt_br, is_system, report_stage_type], index) => ({
  key: key as string,
  name_en: name_en as string,
  name_pt_br: name_pt_br as string,
  sort_order: index + 1,
  is_system: is_system as boolean,
  archived: false,
  report_stage_type: report_stage_type as string,
}));

/** A managed row for a test: an admin-created type by default. */
export function interviewTypeRow(
  overrides: Partial<InterviewTypeRow> & { key: string },
): InterviewTypeRow {
  return {
    name_en: overrides.key,
    name_pt_br: `${overrides.key} (pt)`,
    sort_order: 100,
    is_system: false,
    archived: false,
    report_stage_type: "technical",
    ...overrides,
  };
}
