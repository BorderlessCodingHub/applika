import { useMutation, useQueryClient } from "@tanstack/react-query";

import { TIMELINE_QUERY_KEY } from "@/hooks/use-timeline";
import { services } from "@/services/services";
import type { OwnReport, StageReportPayload } from "@/services/types/timeline";

export interface PutStageReportArgs {
  applicationId: string;
  eventId: string;
  payload: StageReportPayload;
}

/**
 * Shares, changes or skips one event's stage report (ADR-0029,
 * `PUT /applications/{id}/timeline/{event_id}/report`). On success the
 * application's timeline re-reads, so each stage's status pill follows.
 * Callers settle each call with `mutateAsync`: the log-update flow runs it
 * between its steps and must know which call answered.
 */
export function usePutStageReport() {
  const queryClient = useQueryClient();

  return useMutation<OwnReport, unknown, PutStageReportArgs>({
    mutationFn: ({ applicationId, eventId, payload }) =>
      services.timeline.putStageReport(applicationId, eventId, payload),
    onSuccess: (_report, { applicationId }) => {
      void queryClient.invalidateQueries({
        queryKey: TIMELINE_QUERY_KEY.list(applicationId),
      });
    },
  });
}
