import { api } from "@/lib/api-client";
import type {
  CompanyMetrics,
  CompanyProfile,
  CompanyReportsPage,
  CompanyReportsParams,
  CreateCompanyResult,
  FlagReportPayload,
  ICompanyService,
  NewCompanyPayload,
  TopCompany,
} from "@/services/interfaces/i-company-service";
import type { Company } from "@/services/types/applications";

export class CompanyService implements ICompanyService {
  searchCompanies(name?: string): Promise<Company[]> {
    const query = name ? `?name=${encodeURIComponent(name)}` : "";
    return api.get<Company[]>(`/companies${query}`).then((r) => r.data);
  }

  create(data: NewCompanyPayload): Promise<CreateCompanyResult> {
    return api
      .post<Company>("/companies", data)
      .then((r) => ({ company: r.data, created: r.status === 201 }));
  }

  getProfile(companyId: string): Promise<CompanyProfile> {
    return api
      .get<CompanyProfile>(
        `/companies/${encodeURIComponent(companyId)}/profile`,
      )
      .then((r) => r.data);
  }

  listTop(): Promise<TopCompany[]> {
    return api.get<TopCompany[]>("/companies/top").then((r) => r.data);
  }

  getMetrics(companyId: string): Promise<CompanyMetrics> {
    return api
      .get<CompanyMetrics>(
        `/companies/${encodeURIComponent(companyId)}/metrics`,
      )
      .then((r) => r.data);
  }

  listReports(
    companyId: string,
    params?: CompanyReportsParams,
  ): Promise<CompanyReportsPage> {
    return api
      .get<CompanyReportsPage>(
        `/companies/${encodeURIComponent(companyId)}/reports`,
        { params },
      )
      .then((r) => r.data);
  }

  flagReport(publicId: string, data: FlagReportPayload): Promise<void> {
    return api
      .post(`/stage-reports/${encodeURIComponent(publicId)}/flags`, data)
      .then(() => undefined);
  }
}
