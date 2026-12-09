import { api } from "@/lib/api-client";
import type {
  ActivityHeatmapPoint,
  AdminCompaniesParams,
  AdminCompanyRow,
  AdminInterviewType,
  AdminJobRunQueued,
  AdminJobSource,
  AdminPlatform,
  AdminPlatformsParams,
  AdminPlatformStats,
  AdminReportStageType,
  AdminReportWebhook,
  AdminUpdateUser,
  AdminUserDetail,
  AdminUserRow,
  AdminUsersParams,
  CreateCompany,
  CreateReportWebhook,
  InterviewTypeCreate,
  InterviewTypeUpdate,
  PaginatedPlatforms,
  PaginatedResponse,
  ReportStageTypeCreate,
  ReportStageTypeUpdate,
  SeniorityBreakdown,
  TopCompanyStat,
  TopPlatformStat,
  UpdateCompany,
  UpdateAdminJobSource,
  UpdateReportWebhook,
  UserGrowthPoint,
  FlaggedReport,
  FlaggedReportsStatus,
} from "@/services/types/admin";
import type {
  AdminFeature,
  AdminFeatureUsersPage,
  AdminFeatureUsersParams,
  FeatureStage,
} from "@/services/types/features";

export class AdminService {
  // ── Dashboard Analytics ───────────────────────────────────────────

  getStats(): Promise<AdminPlatformStats> {
    return api.get<AdminPlatformStats>("/admin/stats").then((r) => r.data);
  }

  getUsers(
    params?: AdminUsersParams,
  ): Promise<PaginatedResponse<AdminUserRow>> {
    return api
      .get<PaginatedResponse<AdminUserRow>>("/admin/users", { params })
      .then((r) => r.data);
  }

  getUserGrowth(): Promise<UserGrowthPoint[]> {
    return api
      .get<UserGrowthPoint[]>("/admin/users/growth")
      .then((r) => r.data);
  }

  getSeniorityBreakdown(): Promise<SeniorityBreakdown[]> {
    return api
      .get<SeniorityBreakdown[]>("/admin/users/seniority")
      .then((r) => r.data);
  }

  getTopPlatforms(): Promise<TopPlatformStat[]> {
    return api
      .get<TopPlatformStat[]>("/admin/stats/top-platforms")
      .then((r) => r.data);
  }

  getTopCompanies(): Promise<TopCompanyStat[]> {
    return api
      .get<TopCompanyStat[]>("/admin/stats/top-companies")
      .then((r) => r.data);
  }

  getActivityHeatmap(): Promise<ActivityHeatmapPoint[]> {
    return api
      .get<ActivityHeatmapPoint[]>("/admin/stats/activity-heatmap")
      .then((r) => r.data);
  }

  // ── User Management ───────────────────────────────────────────────

  getUser(id: string): Promise<AdminUserDetail> {
    return api.get<AdminUserDetail>(`/admin/users/${id}`).then((r) => r.data);
  }

  updateUser(id: string, data: AdminUpdateUser): Promise<AdminUserDetail> {
    return api
      .patch<AdminUserDetail>(`/admin/users/${id}`, data)
      .then((r) => r.data);
  }

  // ── Company Management ────────────────────────────────────────────

  getCompanies(
    params?: AdminCompaniesParams,
  ): Promise<PaginatedResponse<AdminCompanyRow>> {
    return api
      .get<PaginatedResponse<AdminCompanyRow>>("/admin/companies", { params })
      .then((r) => r.data);
  }

  createCompany(data: CreateCompany): Promise<AdminCompanyRow> {
    return api
      .post<AdminCompanyRow>("/admin/companies", data)
      .then((r) => r.data);
  }

  updateCompany(id: string, data: UpdateCompany): Promise<AdminCompanyRow> {
    return api
      .patch<AdminCompanyRow>(`/admin/companies/${id}`, data)
      .then((r) => r.data);
  }

  deleteCompany(id: string): Promise<void> {
    return api.delete(`/admin/companies/${id}`).then(() => undefined);
  }

  /** `POST /admin/companies/{id}/publish` — 200 (idempotent) | 404 | 409 with the colliding row's detail. */
  publishCompany(id: string): Promise<AdminCompanyRow> {
    return api
      .post<AdminCompanyRow>(`/admin/companies/${id}/publish`)
      .then((r) => r.data);
  }

  // ── Supports: Platforms ───────────────────────────────────────────

  getPlatforms(params?: AdminPlatformsParams): Promise<PaginatedPlatforms> {
    return api
      .get<PaginatedPlatforms>("/admin/platforms", { params })
      .then((r) => r.data);
  }

  /** `POST /admin/platforms/{id}/publish` — same contract as `publishCompany`. */
  publishPlatform(id: string): Promise<AdminPlatform> {
    return api
      .post<AdminPlatform>(`/admin/platforms/${id}/publish`)
      .then((r) => r.data);
  }

  createPlatform(data: { name: string; url?: string }): Promise<AdminPlatform> {
    return api
      .post<AdminPlatform>("/admin/platforms", data)
      .then((r) => r.data);
  }

  updatePlatform(
    id: string,
    data: { name: string; url?: string },
  ): Promise<AdminPlatform> {
    return api
      .patch<AdminPlatform>(`/admin/platforms/${id}`, data)
      .then((r) => r.data);
  }

  deletePlatform(id: string): Promise<void> {
    return api.delete(`/admin/platforms/${id}`).then(() => undefined);
  }

  // Step/feedback definition CRUD removed (PRD 0008, ADR 0012, R-021):
  // `/admin/step-definitions*` and `/admin/feedback-definitions*` now 404 —
  // the web must never call them.

  // ── Report webhooks (ADR-0024) ──────────────────────────────────

  getReportWebhooks(): Promise<AdminReportWebhook[]> {
    return api
      .get<AdminReportWebhook[]>("/admin/report-webhooks")
      .then((r) => r.data);
  }

  createReportWebhook(data: CreateReportWebhook): Promise<AdminReportWebhook> {
    return api
      .post<AdminReportWebhook>("/admin/report-webhooks", data)
      .then((r) => r.data);
  }

  updateReportWebhook(
    id: string,
    data: UpdateReportWebhook,
  ): Promise<AdminReportWebhook> {
    return api
      .patch<AdminReportWebhook>(`/admin/report-webhooks/${id}`, data)
      .then((r) => r.data);
  }

  deleteReportWebhook(id: string): Promise<void> {
    return api.delete(`/admin/report-webhooks/${id}`).then(() => undefined);
  }

  // ── Job sources ─────────────────────────────────────────────────────

  getJobSources(): Promise<AdminJobSource[]> {
    return api.get<AdminJobSource[]>("/admin/jobs/sources").then((r) => r.data);
  }

  /** R-034: a source that is off is skipped by every run. */
  updateJobSource(
    id: string,
    data: UpdateAdminJobSource,
  ): Promise<AdminJobSource> {
    return api
      .patch<AdminJobSource>(`/admin/jobs/sources/${id}`, data)
      .then((r) => r.data);
  }

  /** R-035: 202 queues a run; 409 "A run is already in progress"; 503 "Background service unavailable". */
  startJobRun(): Promise<AdminJobRunQueued> {
    return api.post<AdminJobRunQueued>("/admin/jobs/runs").then((r) => r.data);
  }

  // ── Beta features ───────────────────────────────────────────────────

  /** `GET /admin/features`: every feature with its count, release date and the caller's own access. */
  getFeatures(): Promise<AdminFeature[]> {
    return api.get<AdminFeature[]>("/admin/features").then((r) => r.data);
  }

  /** `GET /admin/features/{key}/users`: the beta list, newest first; 404 "Feature not found". */
  getFeatureUsers(
    key: string,
    params?: AdminFeatureUsersParams,
  ): Promise<AdminFeatureUsersPage> {
    return api
      .get<AdminFeatureUsersPage>(
        `/admin/features/${encodeURIComponent(key)}/users`,
        { params },
      )
      .then((r) => r.data);
  }

  /** `PUT …/users/{user_id}`: 204, idempotent; 404 "Feature not found" | "User not found". */
  addFeatureUser(key: string, userId: string): Promise<void> {
    return api
      .put(`/admin/features/${encodeURIComponent(key)}/users/${userId}`)
      .then(() => undefined);
  }

  /** `DELETE …/users/{user_id}`: 204, idempotent; 404 "Feature not found". */
  removeFeatureUser(key: string, userId: string): Promise<void> {
    return api
      .delete(`/admin/features/${encodeURIComponent(key)}/users/${userId}`)
      .then(() => undefined);
  }

  /** `PATCH /admin/features/{key}` `{stage}`: release, or move back to beta. The list is kept. */
  setFeatureStage(key: string, stage: FeatureStage): Promise<AdminFeature> {
    return api
      .patch<AdminFeature>(`/admin/features/${encodeURIComponent(key)}`, {
        stage,
      })
      .then((r) => r.data);
  }

  /** `PUT …/opt-out`: the caller turns the feature off for themselves only. */
  optOutFeature(key: string): Promise<void> {
    return api
      .put(`/admin/features/${encodeURIComponent(key)}/opt-out`)
      .then(() => undefined);
  }

  /** `DELETE …/opt-out`: the caller turns it back on. */
  optInFeature(key: string): Promise<void> {
    return api
      .delete(`/admin/features/${encodeURIComponent(key)}/opt-out`)
      .then(() => undefined);
  }
  // ── Interview types and report stage types (ADR-0029) ───────────────

  /** `GET /admin/interview-types`: every row, archived ones too, in order. */
  getInterviewTypes(): Promise<AdminInterviewType[]> {
    return api
      .get<AdminInterviewType[]>("/admin/interview-types")
      .then((r) => r.data);
  }

  /** `POST /admin/interview-types` (201); 409 ADM-1019 when the key is taken. */
  createInterviewType(data: InterviewTypeCreate): Promise<AdminInterviewType> {
    return api
      .post<AdminInterviewType>("/admin/interview-types", data)
      .then((r) => r.data);
  }

  /** `PATCH /admin/interview-types/{key}`: rename, or remap the stage it pre-fills. */
  updateInterviewType(
    key: string,
    data: InterviewTypeUpdate,
  ): Promise<AdminInterviewType> {
    return api
      .patch<AdminInterviewType>(
        `/admin/interview-types/${encodeURIComponent(key)}`,
        data,
      )
      .then((r) => r.data);
  }

  /** `POST …/{key}/archive`; 409 ADM-1021 on `unknown`. */
  archiveInterviewType(key: string): Promise<AdminInterviewType> {
    return api
      .post<AdminInterviewType>(
        `/admin/interview-types/${encodeURIComponent(key)}/archive`,
      )
      .then((r) => r.data);
  }

  /** `POST …/{key}/restore`. */
  restoreInterviewType(key: string): Promise<AdminInterviewType> {
    return api
      .post<AdminInterviewType>(
        `/admin/interview-types/${encodeURIComponent(key)}/restore`,
      )
      .then((r) => r.data);
  }

  /** `DELETE …/{key}` (204); 409 ADM-1020 once used, ADM-1021 on `unknown`. */
  deleteInterviewType(key: string): Promise<void> {
    return api
      .delete(`/admin/interview-types/${encodeURIComponent(key)}`)
      .then(() => undefined);
  }

  /** `PUT /admin/interview-types/order` `{keys}` (204). */
  reorderInterviewTypes(keys: string[]): Promise<void> {
    return api
      .put("/admin/interview-types/order", { keys })
      .then(() => undefined);
  }

  /** `GET /admin/report-stage-types`: every row, `other` last. */
  getReportStageTypes(): Promise<AdminReportStageType[]> {
    return api
      .get<AdminReportStageType[]>("/admin/report-stage-types")
      .then((r) => r.data);
  }

  /** `POST /admin/report-stage-types` (201); 422 ADM-1023 past 12 topics. */
  createReportStageType(
    data: ReportStageTypeCreate,
  ): Promise<AdminReportStageType> {
    return api
      .post<AdminReportStageType>("/admin/report-stage-types", data)
      .then((r) => r.data);
  }

  /** `PATCH /admin/report-stage-types/{key}`: names, and topics as a whole. */
  updateReportStageType(
    key: string,
    data: ReportStageTypeUpdate,
  ): Promise<AdminReportStageType> {
    return api
      .patch<AdminReportStageType>(
        `/admin/report-stage-types/${encodeURIComponent(key)}`,
        data,
      )
      .then((r) => r.data);
  }

  /** `POST …/{key}/archive`; 409 ADM-1022 while an interview type pre-fills it. */
  archiveReportStageType(key: string): Promise<AdminReportStageType> {
    return api
      .post<AdminReportStageType>(
        `/admin/report-stage-types/${encodeURIComponent(key)}/archive`,
      )
      .then((r) => r.data);
  }

  /** `POST …/{key}/restore`. */
  restoreReportStageType(key: string): Promise<AdminReportStageType> {
    return api
      .post<AdminReportStageType>(
        `/admin/report-stage-types/${encodeURIComponent(key)}/restore`,
      )
      .then((r) => r.data);
  }

  /** `DELETE …/{key}` (204); 409 ADM-1020 once used. */
  deleteReportStageType(key: string): Promise<void> {
    return api
      .delete(`/admin/report-stage-types/${encodeURIComponent(key)}`)
      .then(() => undefined);
  }

  /** `PUT /admin/report-stage-types/order` `{keys}` (204); `other` stays last. */
  reorderReportStageTypes(keys: string[]): Promise<void> {
    return api
      .put("/admin/report-stage-types/order", { keys })
      .then(() => undefined);
  }

  // ── Flagged reports (ADR-0029) ────────────────────────────────────────

  getFlaggedReports(status: FlaggedReportsStatus): Promise<FlaggedReport[]> {
    return api
      .get<FlaggedReport[]>("/admin/flagged-reports", { params: { status } })
      .then((r) => r.data);
  }

  /** Restore shows it again; remove hides it for good (409 ADM-1024 once resolved). */
  resolveFlaggedReport(
    publicId: string,
    action: "restore" | "remove",
  ): Promise<FlaggedReport> {
    return api
      .post<FlaggedReport>(
        `/admin/flagged-reports/${encodeURIComponent(publicId)}/${action}`,
      )
      .then((r) => r.data);
  }
}
