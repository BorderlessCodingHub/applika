"use client";

import { useSyncExternalStore } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { AxiosError } from "axios";
import { toast } from "sonner";

import { getApiError } from "@/lib/api-client";
import {
  getInterviewTypeCatalog,
  setInterviewTypeCatalog,
  subscribeInterviewTypeCatalog,
} from "@/lib/interview-type-label";
import { services } from "@/services/services";
import type {
  AdminInterviewType,
  AdminReportStageType,
  InterviewTypeCreate,
  InterviewTypeUpdate,
  ReportStageTypeCreate,
  ReportStageTypeUpdate,
} from "@/services/types/admin";
import type {
  InterviewTypeRow,
  ReportStageTypeRow,
} from "@/services/types/timeline";

export const INTERVIEW_TYPES_QUERY_KEY = ["interview-types"] as const;
export const REPORT_STAGE_TYPES_QUERY_KEY = ["report-stage-types"] as const;
export const ADMIN_INTERVIEW_TYPES_KEY = ["admin", "interview-types"] as const;
export const ADMIN_STAGE_TYPES_KEY = ["admin", "report-stage-types"] as const;

/**
 * `GET /interview-types` (ADR-0029): every managed interview type, archived
 * ones too, in the admins' order. Each answer replaces the catalog the
 * labels read (`@/lib/interview-type-label`).
 *
 * No long cache: `staleTime: 0` refetches on every mount and on window
 * focus, so an admin's change reaches the picker at once (PRD 0024
 * permissions). A failed call keeps the last good catalog. `enabled` lets a
 * caller hold it until the session is confirmed.
 */
export function useInterviewTypes(enabled = true) {
  return useQuery({
    queryKey: INTERVIEW_TYPES_QUERY_KEY,
    queryFn: async (): Promise<InterviewTypeRow[]> => {
      const rows = await services.timeline.listInterviewTypes();
      setInterviewTypeCatalog(rows);
      return rows;
    },
    enabled,
    staleTime: 0,
    refetchOnWindowFocus: true,
  });
}

/**
 * `GET /report-stage-types` (ADR-0029, every user since ADR-0033): the
 * stages a new report may pick, with their suggested topics, active rows in
 * the admins' order, Other last. Mount it only where the feature is on (the
 * route is gated: 404 otherwise). Fresh on every mount, like the interview
 * types, so an admin's new stage or topic shows on the next sheet.
 */
export function useReportStageTypes(enabled = true) {
  return useQuery({
    queryKey: REPORT_STAGE_TYPES_QUERY_KEY,
    queryFn: (): Promise<ReportStageTypeRow[]> =>
      services.timeline.listReportStageTypes(),
    enabled,
    staleTime: 0,
  });
}

/**
 * The catalog the labels read, subscribed: a component that names a type
 * re-renders when an answer lands. Needs no query client.
 */
export function useInterviewTypeCatalog(): readonly InterviewTypeRow[] {
  return useSyncExternalStore(
    subscribeInterviewTypeCatalog,
    getInterviewTypeCatalog,
    getInterviewTypeCatalog,
  );
}

// ── Admin (ADR-0029): interview types and report stage types ──────────

export function useAdminInterviewTypes() {
  return useQuery({
    queryKey: ADMIN_INTERVIEW_TYPES_KEY,
    queryFn: () => services.admin.getInterviewTypes(),
    staleTime: 0,
  });
}

export function useAdminReportStageTypes() {
  return useQuery({
    queryKey: ADMIN_STAGE_TYPES_KEY,
    queryFn: () => services.admin.getReportStageTypes(),
    staleTime: 0,
  });
}

/**
 * Both admin lists and every user's catalog move together. Returned to
 * `onSettled`, so a write stays pending until the lists it changed are
 * back: the caller's own `onSettled` (a remap's select) runs on fresh data.
 */
function refreshAll(qc: QueryClient) {
  return Promise.all([
    qc.invalidateQueries({ queryKey: ADMIN_INTERVIEW_TYPES_KEY }),
    qc.invalidateQueries({ queryKey: ADMIN_STAGE_TYPES_KEY }),
    qc.invalidateQueries({ queryKey: INTERVIEW_TYPES_QUERY_KEY }),
  ]);
}

/**
 * What a refusal does: a toast with the server's words (desktop), or
 * nothing when the caller says it in place (`toastError: false`, phone).
 */
export interface InterviewTypeMutationOptions {
  toastError?: boolean;
}

function onRefusal(toastError: boolean) {
  return (err: AxiosError) => {
    if (toastError) toast.error(getApiError(err));
  };
}

export type InterviewTypeAction =
  | { kind: "create"; data: InterviewTypeCreate }
  | { kind: "update"; key: string; data: InterviewTypeUpdate }
  | { kind: "archive"; key: string }
  | { kind: "restore"; key: string }
  | { kind: "delete"; key: string }
  | { kind: "reorder"; keys: string[] };

/** Every interview type write, one mutation (`action.kind` says which). */
export function useInterviewTypeAction({
  toastError = true,
}: InterviewTypeMutationOptions = {}) {
  const qc = useQueryClient();
  return useMutation<
    AdminInterviewType | void,
    AxiosError,
    InterviewTypeAction
  >({
    mutationFn: (action) => {
      const admin = services.admin;
      switch (action.kind) {
        case "create":
          return admin.createInterviewType(action.data);
        case "update":
          return admin.updateInterviewType(action.key, action.data);
        case "archive":
          return admin.archiveInterviewType(action.key);
        case "restore":
          return admin.restoreInterviewType(action.key);
        case "delete":
          return admin.deleteInterviewType(action.key);
        case "reorder":
          return admin.reorderInterviewTypes(action.keys);
      }
    },
    onSettled: () => refreshAll(qc),
    onError: onRefusal(toastError),
  });
}

export type ReportStageTypeAction =
  | { kind: "create"; data: ReportStageTypeCreate }
  | { kind: "update"; key: string; data: ReportStageTypeUpdate }
  | { kind: "archive"; key: string }
  | { kind: "restore"; key: string }
  | { kind: "delete"; key: string }
  | { kind: "reorder"; keys: string[] };

/** Every report stage type write, one mutation. */
export function useReportStageTypeAction({
  toastError = true,
}: InterviewTypeMutationOptions = {}) {
  const qc = useQueryClient();
  return useMutation<
    AdminReportStageType | void,
    AxiosError,
    ReportStageTypeAction
  >({
    mutationFn: (action) => {
      const admin = services.admin;
      switch (action.kind) {
        case "create":
          return admin.createReportStageType(action.data);
        case "update":
          return admin.updateReportStageType(action.key, action.data);
        case "archive":
          return admin.archiveReportStageType(action.key);
        case "restore":
          return admin.restoreReportStageType(action.key);
        case "delete":
          return admin.deleteReportStageType(action.key);
        case "reorder":
          return admin.reorderReportStageTypes(action.keys);
      }
    },
    onSettled: () => refreshAll(qc),
    onError: onRefusal(toastError),
  });
}
