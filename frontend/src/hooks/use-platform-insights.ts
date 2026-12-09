"use client";

import { useQuery } from "@tanstack/react-query";

import { services } from "@/services/services";

export const PLATFORM_INSIGHTS_QUERY_KEY = ["insights", "platforms"] as const;

/**
 * `GET /insights/platforms` (ADR-0029, `platform_insights`). Mount it under
 * `FeatureGate feature="platform_insights"`, or pass `enabled: false`
 * without the feature: no request goes out.
 */
export function usePlatformInsights(enabled = true) {
  return useQuery({
    queryKey: PLATFORM_INSIGHTS_QUERY_KEY,
    queryFn: () => services.statistics.getPlatformInsights(),
    enabled,
  });
}
