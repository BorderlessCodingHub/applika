import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders } from "axios";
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

const answer = (items: PlatformInsight[]) => ({
  min_applications: 20,
  min_users: 5,
  items,
});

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
  getPlatformInsights.mockReset().mockResolvedValue(answer(ROWS));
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
      answer(ROWS.map((item) => ({ ...item, you: null }))),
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
    // Best needs a number: Gupy, below the floor, fills no row.
    expect(card.querySelector('[data-platform="Gupy"]')).toBeNull();
  });

  it("says when the user's one or two platforms are filled with the best overall", async () => {
    getPlatformInsights.mockResolvedValue(
      answer([
        row("Gupy", null, { applications: 9, rate: 0.31 }),
        row("Referral", 0.46, null),
        row("Indeed", 0.11, null),
        // Listed with no number: nobody applied through it.
        row("Remotar", null, null),
      ]),
    );
    render(<PlatformsCard layout="phone" />, { wrapper: wrapper() });

    const card = await screen.findByRole("region", { name: "Job platforms" });
    await waitFor(() =>
      expect(card).toHaveTextContent(
        "Response rate on the platforms you use, then the best on Applika",
      ),
    );
    expect(
      Array.from(card.querySelectorAll("[data-platform]")).map((node) =>
        node.getAttribute("data-platform"),
      ),
    ).toEqual(["Gupy", "Referral", "Indeed"]);
    expect(
      within(card).getByRole("link", { name: "See all 4 platforms" }),
    ).toBeInTheDocument();
  });

  it("says no platform can be compared yet when none has a number and the user used none", async () => {
    getPlatformInsights.mockResolvedValue(
      answer([row("Remotar", null, null), row("Gupy", null, null)]),
    );
    render(<PlatformsCard layout="phone" />, { wrapper: wrapper() });

    const card = await screen.findByRole("region", { name: "Job platforms" });
    expect(
      await within(card).findByText(
        "No platform has enough data to compare yet.",
      ),
    ).toBeVisible();
    expect(card.querySelectorAll("[data-platform]")).toHaveLength(0);
    // The Platforms page still lists them all.
    expect(
      within(card).getByRole("link", { name: "See all 2 platforms" }),
    ).toBeInTheDocument();
  });

  it("fails on a phone with the phone's alert card and its 44px Try again", async () => {
    getPlatformInsights.mockRejectedValue(
      new AxiosError("Server Error", "500", undefined, undefined, {
        status: 500,
        statusText: "Server Error",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { detail: "Boom" },
      }),
    );
    render(
      <div className="ph-app">
        <PlatformsCard layout="phone" />
      </div>,
      { wrapper: wrapper() },
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveClass("ph-alert-card");
    expect(alert).toHaveTextContent("Couldn't load the job platforms.");
    const retry = within(alert).getByRole("button", { name: "Try again" });
    expect(retry).toHaveClass("ph-btn", "ph-sm");
    getPlatformInsights.mockResolvedValue(answer(ROWS));
    await userEvent.setup().click(retry);
    await waitFor(() => expect(getPlatformInsights).toHaveBeenCalledTimes(2));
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
    expect(card).toHaveTextContent(
      "Taxa de resposta nas plataformas que você mais usa",
    );
  });

  it("reads the mixed card in Portuguese", async () => {
    getPlatformInsights.mockResolvedValue(
      answer([
        row("Gupy", null, { applications: 9, rate: 0.31 }),
        row("Referral", 0.46, null),
      ]),
    );
    await renderInPortuguese(<PlatformsCard layout="desktop" />, {
      wrapper: wrapper(),
    });
    const card = await screen.findByRole("region", {
      name: "Plataformas de vaga",
    });
    await waitFor(() =>
      expect(card).toHaveTextContent(
        "Taxa de resposta nas plataformas que você usa e nas melhores do Applika",
      ),
    );
  });
});
