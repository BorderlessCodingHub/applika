"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { COMPANY_QUERY_KEY } from "@/hooks/use-company-reports";
import { services } from "@/services/services";
import type {
  FlaggedReport,
  FlaggedReportsStatus,
} from "@/services/types/admin";

export const FLAGGED_REPORTS_QUERY_KEY = ["admin", "flagged-reports"] as const;

/** `GET /admin/flagged-reports?status=` (ADR-0029, R-020): admin only, not gated. */
export function useFlaggedReports(status: FlaggedReportsStatus) {
  return useQuery({
    queryKey: [...FLAGGED_REPORTS_QUERY_KEY, status],
    queryFn: () => services.admin.getFlaggedReports(status),
    // Users flag at any time: every open of the queue, and every filter,
    // reads it again.
    staleTime: 0,
  });
}

export interface ResolveFlaggedReportArgs {
  publicId: string;
  action: "restore" | "remove";
}

/**
 * Restores or removes a flagged report. Every list re-reads, and so do the
 * company pages: a restore or a remove can move a company across the floor.
 */
export function useResolveFlaggedReport() {
  const queryClient = useQueryClient();

  return useMutation<FlaggedReport, unknown, ResolveFlaggedReportArgs>({
    mutationFn: ({ publicId, action }) =>
      services.admin.resolveFlaggedReport(publicId, action),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: FLAGGED_REPORTS_QUERY_KEY,
      });
      void queryClient.invalidateQueries({ queryKey: COMPANY_QUERY_KEY.all });
    },
  });
}
