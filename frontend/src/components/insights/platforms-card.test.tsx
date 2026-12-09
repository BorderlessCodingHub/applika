import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PlatformsCard } from "@/components/insights/platforms-card";
import type { MyFeature } from "@/services/types/features";
import type { PlatformInsight } from "@/services/types/statistics";
import { renderInPortuguese } from "@/test/portuguese";

const { getPlatformInsights } = vi.hoisted(() => ({
  getPlatformInsights: vi.fn(),
}));

vi.mock("@/services/services", () => ({
  services: {
    statistics: { getPlatformInsights: () => getPlatformInsights() },
    features: { getMine: () => Promise.resolve(features.current) },
  },
}));

const features: { current: MyFeature[] } = {
  current: [{ key: "platform_insights", stage: "beta" }],
};

function row(
  id: string,
  everyone: number | null,
  you: { applications: number; rate: number } | null,
): PlatformInsight {
  return {
    platform_id: id,
    name: id,
    is_public: true,
    everyone:
      everyone === null
        ? null
        : { applications: 50, replied: 10, rate: everyone, users: 9 },
    you: you && { applications: you.applications, replied: 1, rate: you.rate },
  };
}

const ROWS = [
  row("LinkedIn", 0.18, { applications: 21, rate: 0.12 }),
  row("Referral", 0.46, { applications: 2, rate: 0.5 }),
  row("Gupy", null, { applications: 9, rate: 0.31 }),
  row("Indeed", 0.11, null),
];

function wrapper() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  client.setQueryData(["user", "features"], features.current);
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
  };
}

beforeEach(() => {
  getPlatformInsights.mockReset().mockResolvedValue(ROWS);
  features.current = [{ key: "platform_insights", stage: "beta" }];
});

describe("the Job platforms card (R-031, R-035)", () => {
  it("shows the three platforms the user used most, everyone against the user, and See all", async () => {
    render(<PlatformsCard layout="phone" />, { wrapper: wrapper() });

    const card = await screen.findByRole("region", { name: "Job platforms" });
    await waitFor(() =>
      expect(card.querySelectorAll("[data-platform]")).toHaveLength(3),
    );
    expect(
      Array.from(card.querySelectorAll("[data-platform]")).map((node) =>
        node.getAttribute("data-platform"),
      ),
    ).toEqual(["LinkedIn", "Gupy", "Referral"]);
    expect(card).toHaveTextContent(
      "Response rate on the platforms you use most",
    );
    expect(within(card).getByText("Beta")).toBeVisible();
    const gupy = card.querySelector<HTMLElement>('[data-platform="Gupy"]')!;
    expect(gupy).toHaveTextContent("Not enough data yet");
    expect(gupy).toHaveTextContent("9 applications of yours");
    expect(gupy).toHaveTextContent("31%");
    const linkedin = card.querySelector<HTMLElement>(
      '[data-platform="LinkedIn"]',
    )!;
    expect(
      within(linkedin).getByRole("img", { name: "LinkedIn, everyone: 18%" }),
    ).toBeInTheDocument();
    expect(
      within(linkedin).getByRole("img", {
        name: "LinkedIn, you: 12% from 21 applications",
      }),
    ).toBeInTheDocument();
    expect(
      within(card).getByRole("link", { name: "See all 4 platforms" }),
    ).toHaveAttribute("href", "/insights/platforms");
  });

  it("shows the three best overall when the user applied on none", async () => {
    getPlatformInsights.mockResolvedValue(
      ROWS.map((item) => ({ ...item, you: null })),
    );
    render(<PlatformsCard layout="desktop" />, { wrapper: wrapper() });

    const card = await screen.findByRole("region", { name: "Job platforms" });
    await waitFor(() =>
      expect(card).toHaveTextContent(
        "Response rate on the best platforms on Applika",
      ),
    );
    expect(card.querySelectorAll("[data-platform]")).toHaveLength(3);
    expect(within(card).getAllByText("You haven't applied here")).toHaveLength(
      3,
    );
  });

  it("renders nothing and asks nothing without platform_insights", () => {
    features.current = [];
    const { container } = render(<PlatformsCard layout="phone" />, {
      wrapper: wrapper(),
    });
    expect(container).toBeEmptyDOMElement();
    expect(getPlatformInsights).not.toHaveBeenCalled();
  });

  it("reads in Portuguese", async () => {
    await renderInPortuguese(<PlatformsCard layout="phone" />, {
      wrapper: wrapper(),
    });
    const card = await screen.findByRole("region", {
      name: "Plataformas de vaga",
    });
    await waitFor(() => expect(card).toHaveTextContent("Ver as 4 plataformas"));
    expect(card).toHaveTextContent("Todos no Applika");
    expect(card).toHaveTextContent("Ainda não há dados suficientes");
  });
});
