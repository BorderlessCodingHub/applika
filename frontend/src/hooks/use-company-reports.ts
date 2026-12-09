"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";

import { services } from "@/services/services";
import type {
  CompanyReportsPage,
  FlagReportPayload,
} from "@/services/interfaces/i-company-service";

/** The company page lists its reports this many at a time (R-017). */
export const COMPANY_REPORTS_PAGE = 4;

export const COMPANY_QUERY_KEY = {
  all: ["company"] as const,
  profile: (companyId: string) => ["company", companyId, "profile"] as const,
  reports: (companyId: string) => ["company", companyId, "reports"] as const,
  stage: (companyId: string, stage: string | null) =>
    ["company", companyId, "reports", stage ?? "all"] as const,
};

/**
 * `GET /companies/{id}/profile` (ADR-0029). Pass `null` (no company, or no
 * `interview_reports`) and nothing is sent. A private or unknown company is
 * a 404: the caller shows no link and no page.
 */
export function useCompanyProfile(companyId: string | null) {
  return useQuery({
    queryKey: COMPANY_QUERY_KEY.profile(companyId ?? ""),
    queryFn: () => services.companies.getProfile(companyId as string),
    enabled: companyId !== null,
    // Other users' reports move a company across the floor at any time:
    // every page and row that opens reads it again.
    staleTime: 0,
  });
}

/**
 * One stage's reports (`stage`: a stage type key, `outcomes`, or `null` for
 * all), newest stage first, `COMPANY_REPORTS_PAGE` at a time: each "Show
 * more" reads the next page. Below the floor one empty page, no more.
 */
export function useCompanyReports(
  companyId: string | null,
  stage: string | null,
) {
  return useInfiniteQuery({
    queryKey: COMPANY_QUERY_KEY.stage(companyId ?? "", stage),
    queryFn: ({ pageParam }) =>
      services.companies.listReports(companyId as string, {
        ...(stage ? { stage } : {}),
        offset: pageParam,
        limit: COMPANY_REPORTS_PAGE,
      }),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      if (!last.enough_reports) return undefined;
      const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
    enabled: companyId !== null,
    staleTime: 0,
  });
}

export interface FlagReportArgs {
  companyId: string;
  publicId: string;
  payload: FlagReportPayload;
}

type ReportPages = InfiniteData<CompanyReportsPage, number>;

/**
 * Flags a report (`POST /stage-reports/{public_id}/flags`, R-018). The
 * flagger stops seeing it at once: it leaves every cached list of the
 * company now, and the lists re-read (the count and the summary keep it).
 */
export function useFlagReport() {
  const queryClient = useQueryClient();

  return useMutation<void, unknown, FlagReportArgs>({
    mutationFn: ({ publicId, payload }) =>
      services.companies.flagReport(publicId, payload),
    onSuccess: (_answer, { companyId, publicId }) => {
      queryClient.setQueriesData<ReportPages>(
        { queryKey: COMPANY_QUERY_KEY.reports(companyId) },
        (data) =>
          data && {
            ...data,
            pages: data.pages.map((page) =>
              page.enough_reports
                ? {
                    ...page,
                    items: page.items.filter(
                      (item) => item.public_id !== publicId,
                    ),
                    total: Math.max(0, page.total - 1),
                  }
                : page,
            ),
          },
      );
      void queryClient.invalidateQueries({
        queryKey: COMPANY_QUERY_KEY.reports(companyId),
      });
    },
  });
}
