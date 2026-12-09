"use client";

import { useQuery } from "@tanstack/react-query";

import { services } from "@/services/services";

export const PLATFORM_INSIGHTS_QUERY_KEY = ["insights", "platforms"] as const;

/**
 * `GET /insights/platforms` (ADR-0029, `platform_insights`). Mount it only
 * with the feature (`FeatureGate feature="platform_insights"`, or after
 * `useHasFeature`): without it no request goes out.
 */
export function usePlatformInsights() {
  return useQuery({
    queryKey: PLATFORM_INSIGHTS_QUERY_KEY,
    queryFn: () => services.statistics.getPlatformInsights(),
  });
}
