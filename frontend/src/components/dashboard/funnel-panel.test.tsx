import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardPage } from "@/app/(protected)/dashboard/dashboard-page";

import { FunnelPanel } from "./funnel-panel";

/**
 * The dashboard's Funnel panel and the row it shares with the Job platforms
 * card. The owner, 2026-12-09: "move funnel insigts to dashboard as a new
 * panel and remove the page (active, applications and success rate already
 * exists in dashboard)".
 */

const mocks = vi.hoisted(() => ({
  getGeneralStats: vi.fn(),
  getStepConversion: vi.fn(),
  getPlatformInsights: vi.fn(),
  features: [] as { key: string; stage: string }[],
  cycle: { selectedCycleId: null as string | null },
}));

vi.mock("@/services/services", () => ({
  services: {
    statistics: {
      getGeneralStats: (cycleId?: string | null) =>
        mocks.getGeneralStats(cycleId),
      getStepConversion: (cycleId?: string | null) =>
        mocks.getStepConversion(cycleId),
      getPlatformInsights: () => mocks.getPlatformInsights(),
      getTrends: () => Promise.resolve([]),
      getStepAvgDays: () => Promise.resolve([]),
      getPlatformStats: () => Promise.resolve([]),
      getModeStats: () => Promise.resolve({ active: 0, passive: 0 }),
    },
    features: { getMine: () => Promise.resolve(mocks.features) },
    interviewTypes: { list: () => Promise.resolve([]) },
  },
}));

vi.mock("@/contexts/cycle-context", () => ({
  useCycleContext: () => ({
    selectedCycleId: mocks.cycle.selectedCycleId,
    isViewingPastCycle: mocks.cycle.selectedCycleId !== null,
  }),
}));

const STATS = {
  total_applications: 34,
  conversion_rate: 50,
  offers: 2,
  denials: 9,
  active: 12,
};

const CONVERSION = [
  {
    event_type: "interview",
    interview_type: "initial_screening",
    conversion_rate: 50,
    total_applications: 17,
  },
  {
    event_type: "interview",
    interview_type: "technical",
    conversion_rate: 26.5,
    total_applications: 9,
  },
  {
    event_type: "offer",
    interview_type: null,
    conversion_rate: 5.9,
    total_applications: 2,
  },
];

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

beforeEach(() => {
  mocks.getGeneralStats.mockReset().mockResolvedValue(STATS);
  mocks.getStepConversion.mockReset().mockResolvedValue(CONVERSION);
  mocks.getPlatformInsights.mockReset().mockResolvedValue({
    min_applications: 20,
    min_users: 5,
    items: [
      {
        platform_id: "p1",
        name: "Gupy",
        is_public: true,
        everyone: null,
        you: { applications: 3, replied: 1, rate: 1 / 3, users: null },
      },
    ],
  });
  mocks.features = [];
  mocks.cycle.selectedCycleId = null;
});

describe("FunnelPanel", () => {
  it("draws Applied, Screening, Technical and Offer with counts and whole percents", async () => {
    render(<FunnelPanel cycleId="c2" />, { wrapper });

    const panel = screen.getByRole("region", { name: "Funnel" });
    expect(panel).toHaveTextContent("How far your applications get");
    await waitFor(() =>
      expect(panel.querySelectorAll("[data-stage]")).toHaveLength(4),
    );
    const rows = [...panel.querySelectorAll<HTMLElement>("[data-stage]")];
    expect(rows.map((row) => row.textContent)).toEqual([
      "Applied34 100%",
      "Screening17 50%",
      "Technical9 26%",
      "Offer2 6%",
    ]);
    expect(mocks.getGeneralStats).toHaveBeenCalledWith("c2");
    expect(mocks.getStepConversion).toHaveBeenCalledWith("c2");
  });

  it("says a failed load and tries again", async () => {
    mocks.getStepConversion.mockRejectedValueOnce(new Error("Network Error"));
    const user = userEvent.setup();
    render(<FunnelPanel />, { wrapper });

    const panel = screen.getByRole("region", { name: "Funnel" });
    const alert = await within(panel).findByRole("alert");
    expect(panel.querySelector("[data-stage]")).toBeNull();

    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    await waitFor(() =>
      expect(panel.querySelectorAll("[data-stage]")).toHaveLength(4),
    );
    expect(within(panel).queryByRole("alert")).toBeNull();
  });
});

describe("the dashboard at md and up", () => {
  it("ends with the Funnel panel, and no Job platforms card without platform_insights", async () => {
    render(<DashboardPage />, { wrapper });

    const panel = screen.getByRole("region", { name: "Funnel" });
    await waitFor(() =>
      expect(panel.querySelectorAll("[data-stage]")).toHaveLength(4),
    );
    expect(document.querySelector('[data-slot="platforms-card"]')).toBeNull();
    expect(mocks.getPlatformInsights).not.toHaveBeenCalled();
    // The stat cards keep Active and Total, and read the conversion rate.
    expect(screen.getByText("Conversion Rate")).toBeInTheDocument();
  });

  it("puts the Job platforms card beside the funnel with platform_insights", async () => {
    mocks.features = [{ key: "platform_insights", stage: "beta" }];
    render(<DashboardPage />, { wrapper });

    const card = await screen.findByRole("region", { name: "Job platforms" });
    expect(card).toHaveAttribute("data-layout", "desktop");
    await waitFor(() => expect(card).toHaveTextContent("Gupy"));
    const panel = screen.getByRole("region", { name: "Funnel" });
    expect(card.parentElement).toBe(panel.parentElement);
    expect(
      panel.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("reads the funnel of the cycle the header picks", async () => {
    mocks.cycle.selectedCycleId = "c2";
    render(<DashboardPage />, { wrapper });

    await waitFor(() =>
      expect(mocks.getStepConversion).toHaveBeenCalledWith("c2"),
    );
    expect(mocks.getGeneralStats).toHaveBeenCalledWith("c2");
  });
});
