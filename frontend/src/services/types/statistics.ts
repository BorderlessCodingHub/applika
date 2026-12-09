export interface GeneralStats {
  total_applications: number;
  /**
   * The applications with an initial screening interview over all of them,
   * as a percentage with one decimal (5.9 is 5.9%). The API still sends the
   * deprecated `success_rate` (offers over all); the web never reads it.
   */
  conversion_rate: number;
  offers: number;
  denials: number;
  /**
   * AC23 (PRD 0008 addendum): the number of the current user's applications in
   * the same scope/cycle filter as `total_applications` whose `finalized_at`
   * is `null` — "Active" = not closed. Computed server-side; the web must not
   * recompute it from `total_applications`/`offers`/`denials`.
   */
  active: number;
}

export interface ApiTrendPoint {
  application_date: string;
  total_applications: number;
}

export interface TrendPoint {
  application_date: string;
  label: string;
  total_applications: number;
}

import type { TimelineEventType } from "@/components/timeline/timeline-types";

/**
 * One row of `GET /applications/statistics/steps/conversion_rate` (PRD 0008,
 * ADR 0012). A "step" is now a timeline STAGE — an interview type, or
 * `offer`/`denied` — never a step-definition row (R-021/R-023). Every active
 * interview type in the admins' order (an archived one only while the user
 * has events of it), then offer and denied (ADR-0029).
 */
export interface StepConversion {
  event_type: TimelineEventType;
  interview_type: string | null;
  conversion_rate: number;
  total_applications: number;
}

/**
 * One row of `GET /applications/statistics/steps/avarage_days` (sic — the
 * real path). Same stage shape as `StepConversion`.
 */
export interface StepAvgDays {
  event_type: TimelineEventType;
  interview_type: string | null;
  average_days: number;
}

export interface PlatformStat {
  id: string;
  name: string;
  total_applications: number;
}

export interface ModeStat {
  passive: number;
  active: number;
}

/**
 * A reply rate of `GET /insights/platforms` (ADR-0029): `rate` is
 * `replied / applications`, 0 to 1. `users` is set on everyone's rate only.
 */
export interface ReplyRate {
  applications: number;
  replied: number;
  rate: number;
  users?: number | null;
}

/**
 * One job platform of `GET /insights/platforms` (`platform_insights`):
 * `everyone` is `null` below the floors (the API sends no number at all);
 * `you` is `null` when the user never applied there. A platform nobody
 * applied through is listed too, both `null`.
 */
export interface PlatformInsight {
  platform_id: string;
  name: string;
  is_public: boolean;
  everyone: ReplyRate | null;
  you: ReplyRate | null;
}

/**
 * `GET /insights/platforms`: the floors everyone's rate needs (20
 * applications from 5 different users by default; the rule, never a count)
 * and every public platform plus the user's private ones, best for
 * everyone first.
 */
export interface PlatformInsights {
  min_applications: number;
  min_users: number;
  items: PlatformInsight[];
}
