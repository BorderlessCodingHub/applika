import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CycleProvider } from "@/contexts/cycle-context";
import type { MyFeature } from "@/services/types/features";
import type {
  PlatformInsight,
  PlatformInsights,
} from "@/services/types/statistics";
import { renderPhonePage, renderPhoneScreen } from "@/test/phone-screens";
import { renderInPortuguese } from "@/test/portuguese";

import { PlatformsPage } from "./platforms-page";

const { getPlatformInsights, getMine } = vi.hoisted(() => ({
  getPlatformInsights: vi.fn(),
  getMine: vi.fn(),
}));

vi.mock("next/navigation", async () => {
  const mod = await import("@/test/navigation");
  mod.pathname.current = "/insights/platforms";
  return mod.navigationMock;
});

vi.mock("@/services/services", () => ({
  services: {
    statistics: { getPlatformInsights: () => getPlatformInsights() },
    features: { getMine: () => getMine() },
    cycles: { getCycles: () => Promise.resolve([]) },
    users: { getAgenda: () => Promise.resolve([]) },
  },
}));

const INSIGHTS: MyFeature[] = [{ key: "platform_insights", stage: "beta" }];

const ROWS: PlatformInsight[] = [
  {
    platform_id: "p1",
    name: "LinkedIn",
    is_public: true,
    everyone: { applications: 1240, replied: 223, rate: 0.18, users: 230 },
    you: { applications: 21, replied: 3, rate: 0.1429 },
  },
  {
    platform_id: "p2",
    name: "Referral",
    is_public: true,
    everyone: { applications: 180, replied: 83, rate: 0.461, users: 41 },
    you: { applications: 2, replied: 1, rate: 0.5 },
  },
  {
    platform_id: "p3",
    name: "Programathor",
    is_public: true,
    everyone: null,
    you: { applications: 1, replied: 0, rate: 0 },
  },
  {
    platform_id: "p4",
    name: "Wellfound",
    is_public: true,
    everyone: { applications: 95, replied: 21, rate: 0.22, users: 18 },
    you: null,
  },
  // Every public platform is listed: one nobody applied through has no
  // number at all (D12).
  {
    platform_id: "p5",
    name: "Remotar",
    is_public: true,
    everyone: null,
    you: null,
  },
];

/** The API's answer: its floors (here not the defaults) and the rows. */
const ANSWER: PlatformInsights = {
  min_applications: 30,
  min_users: 6,
  items: ROWS,
};

beforeEach(() => {
  getPlatformInsights.mockReset().mockResolvedValue(ANSWER);
  getMine.mockReset().mockResolvedValue(INSIGHTS);
});

const order = (root: HTMLElement) =>
  Array.from(root.querySelectorAll("[data-platform]")).map((node) =>
    node.getAttribute("data-platform"),
  );

describe("Platforms below md (R-031..R-035)", () => {
  it("lists every platform best first, the floor and the user's own words, and what a reply is", async () => {
    const user = userEvent.setup();
    await renderPhoneScreen("/insights/platforms", <PlatformsPage />, {
      features: INSIGHTS,
    });

    const screenRoot = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="phone-insights-platforms"]',
      );
      expect(node?.querySelector("[data-platform]")).toBeTruthy();
      return node!;
    });
    expect(
      within(screenRoot).getByRole("heading", {
        level: 1,
        name: "Job platforms",
      }),
    ).toBeInTheDocument();
    expect(order(screenRoot)).toEqual(["p2", "p4", "p1", "p3", "p5"]);

    const nobody = screenRoot.querySelector<HTMLElement>(
      '[data-platform="p5"]',
    )!;
    expect(nobody).toHaveTextContent("Not enough data yet");
    expect(nobody).toHaveTextContent("You haven't applied here");
    expect(nobody).not.toHaveTextContent(/\d/);

    const below = screenRoot.querySelector<HTMLElement>(
      '[data-platform="p3"]',
    )!;
    expect(below).toHaveTextContent("Not enough data yet");
    expect(below).not.toHaveTextContent(/apps ·/);
    expect(below).toHaveTextContent("1 yours");
    const unused = screenRoot.querySelector<HTMLElement>(
      '[data-platform="p4"]',
    )!;
    expect(unused).toHaveTextContent("You haven't applied here");
    expect(unused).toHaveTextContent("22%");
    const linkedin = screenRoot.querySelector<HTMLElement>(
      '[data-platform="p1"]',
    )!;
    expect(linkedin).toHaveTextContent("1,240 apps · 230 people · 21 yours");
    expect(linkedin).toHaveTextContent("18%");
    expect(linkedin).toHaveTextContent("14%");
    // The floors in the definition are the API's, not the web's.
    expect(
      within(screenRoot).getByText(/A reply is any interview, offer or denial/),
    ).toHaveTextContent(
      "Everyone's rate shows once a platform has 30 applications from at least 6 people.",
    );
    // The back bar returns to Today, where the Job platforms card is.
    expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute(
      "href",
      "/dashboard",
    );

    await user.click(
      within(screenRoot).getByRole("radio", { name: "Most used by you" }),
    );
    expect(order(screenRoot)).toEqual(["p1", "p2", "p3", "p4", "p5"]);
  });

  it("reads in Portuguese", async () => {
    await renderPhoneScreen("/insights/platforms", <PlatformsPage />, {
      features: INSIGHTS,
      locale: "pt-BR",
    });
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Plataformas de vaga",
      }),
    ).toBeInTheDocument();
    expect(
      (await screen.findAllByText("Ainda não há dados suficientes"))[0],
    ).toBeVisible();
    expect(screen.getAllByText("Você não se candidatou aqui")[0]).toBeVisible();
    expect(
      screen.getByRole("radio", { name: "Mais usadas por você" }),
    ).toBeInTheDocument();
    // Ghosted reads as the denied reason's own pt label.
    expect(
      screen.getByText(/exceto uma recusa marcada como Sem retorno\./),
    ).toHaveTextContent(
      "quando uma plataforma tem 30 candidaturas de pelo menos 6 pessoas",
    );
  });

  it("is a page not found without platform_insights, and asks for nothing", async () => {
    getMine.mockResolvedValue([]);
    await renderPhoneScreen("/insights/platforms", <PlatformsPage />);
    expect(await screen.findByText("Oops! Page not found")).toBeVisible();
    expect(getPlatformInsights).not.toHaveBeenCalled();
  });
});

describe("Platforms at md and up (DeskPlatforms)", () => {
  it("is a table sorted by everyone's rate, re-sorted by the user's applications", async () => {
    const user = userEvent.setup();
    const { viewport } = renderPhonePage(<PlatformsPage />, {
      features: INSIGHTS,
    });
    viewport.setPhone(false);

    const table = await screen.findByRole("table");
    await waitFor(() =>
      expect(order(table)).toEqual(["p2", "p4", "p1", "p3", "p5"]),
    );
    const below = table.querySelector<HTMLElement>('[data-platform="p3"]')!;
    expect(below).toHaveTextContent("Not enough data yet");
    // The sample cell: a dash the eye reads, words a screen reader reads.
    const sample = within(below).getAllByRole("cell")[1];
    expect(sample.querySelector('[aria-hidden="true"]')).toHaveTextContent("—");
    expect(sample.querySelector(".sr-only")).toHaveTextContent(
      "Not enough data yet",
    );
    const nobody = table.querySelector<HTMLElement>('[data-platform="p5"]')!;
    expect(nobody).toHaveTextContent("You haven't applied here");
    expect(
      screen.getByRole("columnheader", { name: /Everyone's reply rate/ }),
    ).toHaveAttribute("aria-sort", "descending");

    await user.click(screen.getByRole("button", { name: /Your apps/ }));
    expect(order(table)).toEqual(["p1", "p2", "p3", "p4", "p5"]);
    expect(
      screen.getByRole("columnheader", { name: /Your apps/ }),
    ).toHaveAttribute("aria-sort", "descending");
    // The crumb returns to the dashboard, where the Job platforms card is.
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
  });

  it("reads in Portuguese at md and up", async () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    client.setQueryData(["user", "features"], INSIGHTS);
    await renderInPortuguese(<PlatformsPage />, {
      wrapper: ({ children }) => (
        <QueryClientProvider client={client}>
          <CycleProvider>{children}</CycleProvider>
        </QueryClientProvider>
      ),
    });
    const table = await screen.findByRole("table");
    expect(
      screen.getByRole("heading", { level: 1, name: "Plataformas de vaga" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: /Taxa de resposta de todos/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Suas candidaturas/ }),
    ).toBeInTheDocument();
    const linkedin = await waitFor(() => {
      const node = table.querySelector<HTMLElement>('[data-platform="p1"]');
      expect(node).not.toBeNull();
      return node!;
    });
    expect(linkedin).toHaveTextContent("1.240 candidaturas · 230 pessoas");
    expect(table.querySelector('[data-platform="p3"]')).toHaveTextContent(
      "Ainda não há dados suficientes",
    );
    expect(table.querySelector('[data-platform="p4"]')).toHaveTextContent(
      "Você não se candidatou aqui",
    );
    expect(screen.getByRole("link", { name: "Painel" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(
      screen.getByText(/exceto uma recusa marcada como Sem retorno/),
    ).toHaveTextContent(
      "quando uma plataforma tem 30 candidaturas de pelo menos 6 pessoas",
    );
  });
});
