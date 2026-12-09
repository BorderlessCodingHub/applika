"use client";

import { InsightsDesktop } from "@/components/insights/insights-desktop";
import { InsightsScreen } from "@/components/phone/screens/insights-screen";
import { useIsPhone } from "@/hooks/use-is-phone";

/**
 * `/insights`: the Insights board below md (`InsightsScreen`), the
 * DeskInsights page at md and up (`InsightsDesktop`). One address at both
 * widths since the owner's "Build a desktop /insights page" (2026-12-08),
 * which reversed PRD 0021 Q9's redirect to the dashboard.
 */
export function InsightsPage() {
  const isPhone = useIsPhone();
  return isPhone ? <InsightsScreen /> : <InsightsDesktop />;
}
