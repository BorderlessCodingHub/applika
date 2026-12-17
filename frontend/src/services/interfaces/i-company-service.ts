import type { Company } from "@/services/types/applications";
import type { ReportKind } from "@/services/types/timeline";

export interface NewCompanyPayload {
  name: string;
  url: string;
}

export interface CreateCompanyResult {
  company: Company;
  /** `true` on a 201 (new row); `false` on a 200 (reused an existing visible name+url match, R-021). */
  created: boolean;
}

// ── The company page (ADR-0029, every user since ADR-0033) ───────────────

/** One stage of the summary: interview reports only, the admins' order, Other last. */
export interface CompanyStageSummary {
  stage_type: string;
  name_en: string;
  name_pt_br: string;
  /** 1 (very easy) to 5, one decimal. */
  avg_difficulty: number;
  reports: number;
}

/** A topic the reports name: `label_en` and `label_pt_br` when it matched a suggestion. */
export interface CompanyTopicCount {
  label: string;
  label_en?: string | null;
  label_pt_br?: string | null;
  count: number;
}

/** Counts by value: how denials were told, their feedback, how offers came. */
export interface CompanyOutcomes {
  denied_how: Record<string, number>;
  feedback: Record<string, number>;
  offer_how: Record<string, number>;
}

/**
 * `GET /companies/{id}/profile`. Below the floor (fewer than `min_authors`
 * different users' visible reports) only `enough_reports: false`: no count,
 * no summary, for every caller. `min_authors` is the floor itself (3 by
 * default), sent in both shapes so the page states the rule it applies.
 */
export type CompanyProfile =
  | {
      id: string;
      name: string;
      url: string;
      enough_reports: false;
      min_authors: number;
    }
  | {
      id: string;
      name: string;
      url: string;
      enough_reports: true;
      min_authors: number;
      report_count: number;
      summary: {
        stages: CompanyStageSummary[];
        top_topics: CompanyTopicCount[];
        outcomes: CompanyOutcomes;
      };
    };

/**
 * A report on the company page: its content and its month, never its
 * author, application, role or date. The caller's own are unmarked.
 */
export interface PublishedReport {
  public_id: string;
  kind: ReportKind;
  stage_type: string | null;
  stage_type_name_en: string | null;
  stage_type_name_pt_br: string | null;
  /** The name an Other stage was given. */
  stage_name: string | null;
  topics: string[];
  difficulty: number | null;
  notes: string | null;
  how: string | null;
  feedback: string | null;
  negotiation: string | null;
  /** `YYYY-MM`. */
  month: string;
}

/** `GET /companies/{id}/reports`: no `total` below the floor. */
export type CompanyReportsPage =
  | { enough_reports: false; items: [] }
  | { enough_reports: true; items: PublishedReport[]; total: number };

/** A stage type key, or `outcomes` (offer and denied reports); absent: all. */
export interface CompanyReportsParams {
  stage?: string;
  offset?: number;
  limit?: number;
}

export type FlagReason =
  | "identifies"
  | "abusive"
  | "false"
  | "other_company"
  | "other";

export interface FlagReportPayload {
  reason: FlagReason;
  /** Up to 500 characters. */
  details?: string;
}

/**
 * `GET /companies/{id}/metrics` (ADR-0032). Rates are 0..1. Below the floor
 * (applications from fewer than `min_users` different users) only the rule.
 */
export type CompanyMetrics =
  | { enough_data: false; min_users: number }
  | {
      enough_data: true;
      min_users: number;
      response_rate: number;
      /** `null` when too few users got a reply. */
      median_days_to_reply: number | null;
      stages: {
        stage_type: string;
        name_en: string;
        name_pt_br: string;
        rate: number;
      }[];
      offer_rate: number;
      applications: number;
      score: number;
      average_score: number;
      /** The three titles with most applications. */
      top_roles: { name: string; applications: number }[];
    };

/** One row of `GET /companies/top` (ADR-0032). */
export interface TopCompany {
  id: string;
  name: string;
  applications: number;
  /** The Applika score, 0 to 100, and the average of every company. */
  score: number;
  average_score: number;
}

export interface ICompanyService {
  /** `GET /companies/top` — the ten with most applications. */
  listTop(): Promise<TopCompany[]>;
  /**
   * `GET /companies?name=` — visible companies (public + the caller's
   * private ones), searched by name. `name` omitted or blank hits
   * `GET /companies` with no query: every visible company, so
   * the picker can list them on open (AC1), the same as `IPlatformService.list`.
   */
  searchCompanies(name?: string): Promise<Company[]>;
  /** `POST /companies` — 201 new, or 200 reusing an existing visible name+url match. */
  create(data: NewCompanyPayload): Promise<CreateCompanyResult>;
  /** `GET /companies/{id}/profile` — 404 for a private or unknown company. */
  getProfile(companyId: string): Promise<CompanyProfile>;
  /** `GET /companies/{id}/metrics` — 404 for a private or unknown company. */
  getMetrics(companyId: string): Promise<CompanyMetrics>;
  /** `GET /companies/{id}/reports` — newest stage first, the caller's flags left out. */
  listReports(
    companyId: string,
    params?: CompanyReportsParams,
  ): Promise<CompanyReportsPage>;
  /** `POST /stage-reports/{public_id}/flags` — 204, a repeat too. */
  flagReport(publicId: string, data: FlagReportPayload): Promise<void>;
}
