import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CompanyReportsLink } from "@/components/company/company-reports-link";
import { TimelinePanel } from "@/components/timeline/timeline-panel";
import type { CompanyProfile } from "@/services/interfaces/i-company-service";
import type { MyFeature } from "@/services/types/features";
import { renderInPortuguese } from "@/test/portuguese";

const { getProfile } = vi.hoisted(() => ({ getProfile: vi.fn() }));

vi.mock("@/services/services", () => ({
  services: {
    companies: { getProfile: (...args: unknown[]) => getProfile(...args) },
    features: { getMine: () => Promise.resolve(features.current) },
  },
}));

const features: { current: MyFeature[] } = {
  current: [{ key: "interview_reports", stage: "beta" }],
};

const BELOW: CompanyProfile = {
  id: "c1",
  name: "Northwind Labs",
  url: "https://northwind.example",
  enough_reports: false,
  min_authors: 3,
};

const ABOVE: CompanyProfile = {
  ...BELOW,
  enough_reports: true,
  report_count: 12,
  summary: {
    stages: [],
    top_topics: [],
    outcomes: { denied_how: {}, feedback: {}, offer_how: {} },
  },
};

function client() {
  const query = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  query.setQueryData(["user", "features"], features.current);
  return query;
}

function renderLink(companyId: string | null = "c1") {
  return render(
    <QueryClientProvider client={client()}>
      <CompanyReportsLink companyId={companyId} applicationId="a7" />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  getProfile.mockReset();
  features.current = [{ key: "interview_reports", stage: "beta" }];
});

describe("the application's company row (R-014)", () => {
  it("says Not enough reports yet below the floor, never a count", async () => {
    getProfile.mockResolvedValue(BELOW);
    renderLink();

    const link = await screen.findByRole("link", {
      name: /Not enough reports yet/,
    });
    expect(link).toHaveAttribute("href", "/companies/view?id=c1&app=a7");
    expect(link).toHaveTextContent("Northwind Labs page");
    expect(link).not.toHaveTextContent(/\d/);
  });

  it("says how many reports the company holds above the floor", async () => {
    getProfile.mockResolvedValue(ABOVE);
    renderLink();

    const link = await screen.findByRole("link", {
      name: /12 interview reports/,
    });
    expect(link).toHaveTextContent("From candidates · Northwind Labs page");
  });

  it("shows nothing for a private or unknown company", async () => {
    getProfile.mockRejectedValue(
      new AxiosError("Not Found", "404", undefined, undefined, {
        status: 404,
        statusText: "Not Found",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { detail: "Not Found", code: "GEN-1001" },
      }),
    );
    const { container } = renderLink();
    await waitFor(() => expect(getProfile).toHaveBeenCalledWith("c1"));
    expect(container).toBeEmptyDOMElement();
  });

  it("shows nothing and asks nothing with no company or without the feature", () => {
    const none = renderLink(null);
    expect(none.container).toBeEmptyDOMElement();
    none.unmount();

    features.current = [];
    const off = renderLink();
    expect(off.container).toBeEmptyDOMElement();
    expect(getProfile).not.toHaveBeenCalled();
  });

  it("reads in Portuguese", async () => {
    getProfile.mockResolvedValue(BELOW);
    await renderInPortuguese(
      <QueryClientProvider client={client()}>
        <CompanyReportsLink companyId="c1" applicationId="a7" />
      </QueryClientProvider>,
    );
    const link = await screen.findByRole("link", {
      name: /Ainda não há relatos suficientes/,
    });
    expect(link).toHaveTextContent("Página da Northwind Labs");
  });

  it("sits in the desktop timeline panel, above the events", async () => {
    getProfile.mockResolvedValue(BELOW);
    render(
      <QueryClientProvider client={client()}>
        <TimelinePanel
          events={[]}
          company={{ id: "c1", applicationId: "a7" }}
        />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("link", { name: /Not enough reports yet/ }),
    ).toHaveAttribute("href", "/companies/view?id=c1&app=a7");
  });
});
