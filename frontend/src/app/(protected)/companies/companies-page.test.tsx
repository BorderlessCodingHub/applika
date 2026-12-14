import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderPhonePage } from "@/test/phone-screens";
import type { MyFeature } from "@/services/types/features";

import { CompaniesPage } from "./companies-page";

const { searchCompanies, listTop } = vi.hoisted(() => ({
  searchCompanies: vi.fn(),
  listTop: vi.fn(),
}));

vi.mock("next/navigation", async () => {
  const mod = await import("@/test/navigation");
  return mod.navigationMock;
});

vi.mock("@/services/services", () => ({
  services: {
    companies: {
      searchCompanies: (...args: unknown[]) => searchCompanies(...args),
      listTop: () => listTop(),
    },
    features: {
      getMine: () =>
        Promise.resolve([{ key: "interview_reports", stage: "general" }]),
    },
    cycles: { getCycles: () => Promise.resolve([]) },
    users: { getAgenda: () => Promise.resolve([]) },
  },
}));

const REPORTS: MyFeature[] = [{ key: "interview_reports", stage: "general" }];

beforeEach(() => {
  searchCompanies.mockReset();
  listTop.mockResolvedValue([]);
});

describe("CompaniesPage on a phone", () => {
  it("lists public companies only, each linking to its page", async () => {
    searchCompanies.mockResolvedValue([
      { id: "c1", name: "Northwind", url: "https://n.example" },
      {
        id: "c2",
        name: "Northwind Private",
        url: "https://p.example",
        is_public: false,
      },
    ]);
    renderPhonePage(<CompaniesPage />, { features: REPORTS });

    await userEvent.type(await screen.findByRole("searchbox"), "North");

    const link = await screen.findByRole("link", { name: /Northwind/ });
    expect(link).toHaveAttribute("href", "/companies/view?id=c1");
    expect(screen.queryByText("Northwind Private")).not.toBeInTheDocument();
    expect(searchCompanies).toHaveBeenCalledWith("north");
  });

  it("opens on the companies with most applications", async () => {
    listTop.mockResolvedValue([
      {
        id: "c9",
        name: "Contoso",
        applications: 12,
        score: 49,
        average_score: 27,
      },
    ]);
    renderPhonePage(<CompaniesPage />, { features: REPORTS });

    const link = await screen.findByRole("link", { name: /Contoso/ });
    expect(link).toHaveAttribute("href", "/companies/view?id=c9");
    expect(screen.getByText("12 applications")).toBeInTheDocument();
    expect(screen.getByText("49")).toBeInTheDocument();
  });

  it("asks nothing for one letter", async () => {
    renderPhonePage(<CompaniesPage />, { features: REPORTS });

    await userEvent.type(await screen.findByRole("searchbox"), "n");

    expect(screen.getByText("Type at least 2 letters.")).toBeInTheDocument();
    expect(searchCompanies).not.toHaveBeenCalled();
  });
});
