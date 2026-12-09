"use client";

import { useState } from "react";

import { FeatureGate } from "@/components/features/feature-gate";
import { PlatformsDesktopView } from "@/components/insights/platforms-desktop";
import { InsightsPlatformsScreenView } from "@/components/phone/screens/insights-platforms-screen";
import { useHasFeature } from "@/hooks/use-features";
import { useIsPhone } from "@/hooks/use-is-phone";
import { usePlatformInsights } from "@/hooks/use-platform-insights";
import { errorWords } from "@/lib/api-error-message";
import { sortPlatforms, type PlatformSort } from "@/lib/platform-insights";

/**
 * `/insights/platforms` (R-031..R-035), behind `platform_insights`: the
 * Platforms board below md, DeskPlatforms at md and up, one address.
 */
export function PlatformsPage() {
  return (
    <FeatureGate feature="platform_insights">
      <Platforms />
    </FeatureGate>
  );
}

/** Mounted only with the feature, so the request never goes out without it. */
function Platforms() {
  const query = usePlatformInsights();
  const beta = useHasFeature("platform_insights").stage === "beta";
  const [sort, setSort] = useState<PlatformSort>("best");
  const isPhone = useIsPhone();

  const props = {
    rows: query.data ? sortPlatforms(query.data.items, sort) : null,
    floors: query.data
      ? {
          applications: query.data.min_applications,
          users: query.data.min_users,
        }
      : null,
    error: query.isError
      ? {
          message: errorWords(query.error),
          onRetry: () => void query.refetch(),
          retrying: query.isFetching,
        }
      : null,
    sort,
    onSortChange: setSort,
    beta,
  };

  return isPhone ? (
    <InsightsPlatformsScreenView {...props} />
  ) : (
    <PlatformsDesktopView {...props} />
  );
}
