import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { InsightsDesktopView } from "@/components/insights/insights-desktop";
import { renderInPortuguese } from "@/test/portuguese";

vi.mock("@/services/services", () => ({
  services: {
    features: {
      getMine: () =>
        Promise.resolve([{ key: "platform_insights", stage: "beta" }]),
    },
    statistics: {
      getPlatformInsights: () =>
        Promise.resolve({
          min_applications: 20,
          min_users: 5,
          items: [
            {
              platform_id: "p1",
              name: "Gupy",
              is_public: true,
              everyone: null,
              you: { applications: 3, replied: 1, rate: 1 / 3 },
            },
            {
              platform_id: "p2",
              name: "LinkedIn",
              is_public: true,
              everyone: { applications: 40, replied: 12, rate: 0.3, users: 9 },
              you: null,
            },
          ],
        }),
    },
  },
}));

function wrapper({ children }: { children: React.ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  client.setQueryData(
    ["user", "features"],
    [{ key: "platform_insights", stage: "beta" }],
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

describe("DeskInsights in Portuguese", () => {
  it("reads the title, the tiles, the funnel and the Job platforms card", async () => {
    await renderInPortuguese(
      <InsightsDesktopView
        archived
        summary={{
          status: "ready",
          data: { successRate: 5.9, offers: 2, applications: 1234, active: 12 },
        }}
        funnel={{
          status: "ready",
          data: [
            { stage: "applied", count: 34, percent: 100 },
            { stage: "screening", count: 17, percent: 50 },
            { stage: "technical", count: 6, percent: 18 },
            { stage: "offer", count: 2, percent: 6 },
          ],
        }}
      />,
      { wrapper },
    );

    const page = document.querySelector<HTMLElement>(
      '[data-slot="insights-desktop"]',
    )!;
    expect(
      within(page).getByRole("heading", { level: 1, name: "Insights" }),
    ).toBeInTheDocument();
    expect(page).toHaveTextContent("Vendo um ciclo arquivado");
    expect(
      within(page).getByRole("region", { name: "Taxa de sucesso" }),
    ).toHaveTextContent("5,9%");
    expect(
      within(page).getByRole("region", { name: "Candidaturas" }),
    ).toHaveTextContent("1.234");
    expect(
      within(page).getByRole("region", { name: "Ativas" }),
    ).toHaveTextContent("12");
    const funnel = within(page).getByRole("region", {
      name: "Funil de etapas",
    });
    expect(funnel).toHaveTextContent("Até onde suas candidaturas chegam");
    expect(funnel.querySelector('[data-stage="screening"]')).toHaveTextContent(
      /Triagem\s*17\s*50%/,
    );

    const card = await screen.findByRole("region", {
      name: "Plataformas de vaga",
    });
    await waitFor(() => expect(card).toHaveTextContent("Gupy"));
    expect(card).toHaveTextContent(
      "Taxa de resposta nas plataformas que você usa e nas melhores do Applika",
    );
    expect(card).toHaveTextContent("Ainda não há dados suficientes");
    expect(card).toHaveTextContent("Você não se candidatou aqui");
    expect(
      within(card).getByRole("link", { name: "Ver as 2 plataformas" }),
    ).toHaveAttribute("href", "/insights/platforms");
  });

  it("says a failed load of the stats once, in Portuguese", async () => {
    await renderInPortuguese(
      <InsightsDesktopView
        archived={false}
        summary={{
          status: "error",
          message: "Algo deu errado",
          onRetry: vi.fn(),
        }}
        funnel={{
          status: "error",
          message: "Algo deu errado",
          onRetry: vi.fn(),
        }}
      />,
      { wrapper },
    );
    const page = document.querySelector<HTMLElement>(
      '[data-slot="insights-desktop"]',
    )!;
    const alerts = within(page)
      .getAllByRole("alert")
      .filter((node) => node.closest('[data-slot="platforms-card"]') === null);
    expect(alerts).toHaveLength(1);
    expect(
      within(alerts[0]).getByRole("button", { name: "Tentar de novo" }),
    ).toBeInTheDocument();
  });
});
