import type { GeneralStats, StepConversion } from "@/services/types/statistics";

/** The funnel's rows, in order: every application, then how far they got. */
export const FUNNEL_STAGES = [
  "applied",
  "screening",
  "technical",
  "offer",
] as const;

export type FunnelStage = (typeof FUNNEL_STAGES)[number];

export interface FunnelRow {
  stage: FunnelStage;
  count: number;
  /** Whole percent of Applied (the bar draws at least 3%). */
  percent: number;
}

/** A stage the funnel reads from the statistics rows. */
interface StageKey {
  event_type: StepConversion["event_type"];
  interview_type: StepConversion["interview_type"];
}

const STAGES: Record<Exclude<FunnelStage, "applied">, StageKey> = {
  screening: { event_type: "interview", interview_type: "initial_screening" },
  technical: { event_type: "interview", interview_type: "technical" },
  offer: { event_type: "offer", interview_type: null },
};

/**
 * The funnel: Applied = every application; Screening, Technical and Offer =
 * the applications that reached that stage (the conversion row's
 * `total_applications`), each as a whole percent of Applied.
 */
export function funnel(
  general: GeneralStats,
  conversion: readonly StepConversion[],
): FunnelRow[] {
  const applied = general.total_applications;
  const percent = (count: number) =>
    applied > 0 ? Math.round((count / applied) * 100) : 0;
  const count = (key: StageKey) =>
    conversion.find(
      (row) =>
        row.event_type === key.event_type &&
        (row.interview_type ?? null) === key.interview_type,
    )?.total_applications ?? 0;
  return FUNNEL_STAGES.map((stage) => {
    const n = stage === "applied" ? applied : count(STAGES[stage]);
    return { stage, count: n, percent: percent(n) };
  });
}
