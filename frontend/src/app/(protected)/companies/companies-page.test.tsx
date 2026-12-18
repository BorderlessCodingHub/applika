import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderPhonePage, renderPhoneScreen } from "@/test/phone-screens";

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
    features: { getMine: () => Promise.resolve([]) },
    cycles: { getCycles: () => Promise.resolve([]) },
    users: { getAgenda: () => Promise.resolve([]) },
  },
}));

const TOP = [
  { id: "c9", name: "Contoso", applications: 12, score: 49, average_score: 27 },
  { id: "c8", name: "Fabrikam", applications: 9, score: 20, average_score: 27 },
];

beforeEach(async () => {
  searchCompanies.mockReset();
  listTop.mockResolvedValue([]);
  const { setLocation } = await import("@/test/navigation");
  setLocation("/companies");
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
    renderPhonePage(<CompaniesPage />);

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
    renderPhonePage(<CompaniesPage />);

    const link = await screen.findByRole("link", { name: /Contoso/ });
    expect(link).toHaveAttribute("href", "/companies/view?id=c9");
    expect(screen.getByText("12 applications")).toBeInTheDocument();
    expect(screen.getByText("49")).toBeInTheDocument();
  });

  it("ranks the top ten with the score against the average", async () => {
    listTop.mockResolvedValue(TOP);
    renderPhonePage(<CompaniesPage />);

    const list = await screen.findByRole("region", {
      name: "Most applications",
    });
    expect(list).toHaveTextContent("Platform average 27");
    const rows = within(list).getAllByRole("link");
    expect(rows.map((row) => row.getAttribute("href"))).toEqual([
      "/companies/view?id=c9",
      "/companies/view?id=c8",
    ]);
    expect(rows[0]).toHaveAccessibleName(/Applika score: 49/);
    // The pill's colour is never the only sign: the standing is in words.
    expect(rows[0]).toHaveAccessibleName(/49 \(Above average\)/);
    expect(rows[1]).toHaveAccessibleName(/20 \(Below average\)/);
  });

  it("goes back to Today when opened from its Companies card", async () => {
    listTop.mockResolvedValue(TOP);
    const { setLocation } = await import("@/test/navigation");
    setLocation("/companies?from=today");
    await renderPhoneScreen("/companies", <CompaniesPage />);

    expect(await screen.findByRole("link", { name: "Today" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    // A company opened from here comes back here, not to the Account hub.
    expect(
      await screen.findByRole("link", { name: /Contoso/ }),
    ).toHaveAttribute("href", "/companies/view?id=c9&from=today");
  });

  it("asks nothing for one letter", async () => {
    renderPhonePage(<CompaniesPage />);

    await userEvent.type(await screen.findByRole("searchbox"), "n");

    expect(screen.getByText("Type at least 2 letters.")).toBeInTheDocument();
    expect(searchCompanies).not.toHaveBeenCalled();
  });
});

describe("CompaniesPage at md and up", () => {
  it("ranks the top ten as a table, beside what the score means and the floor", async () => {
    listTop.mockResolvedValue(TOP);
    const { viewport } = renderPhonePage(<CompaniesPage />);
    viewport.setPhone(false);

    const desk = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="companies-desktop"]',
      );
      expect(node).not.toBeNull();
      return node!;
    });
    const list = await within(desk).findByRole("region", {
      name: "Most applications",
    });
    const rows = within(list).getAllByRole("link");
    expect(rows).toHaveLength(2);
    expect(list).toHaveTextContent("12 applications");
    // The bar is drawn for the eye only: the row says the standing.
    expect(rows[0]).toHaveAccessibleName(/Applika score: 49 \(Above average\)/);
    expect(rows[1]).toHaveAccessibleName(/Applika score: 20 \(Below average\)/);
    expect(
      within(desk).getByRole("heading", {
        name: "What the Applika score means",
      }),
    ).toBeInTheDocument();
    // The bands sit around today's average, NEAR_AVERAGE points each way.
    expect(desk).toHaveTextContent("Above average: 33 and up");
    expect(desk).toHaveTextContent("Average: 22 to 32");
    expect(desk).toHaveTextContent("Below average: 21 and under");
    expect(
      within(desk).getByRole("heading", {
        name: "Why some companies show no numbers",
      }),
    ).toBeInTheDocument();
  });
});

describe("the score bands", () => {
  it("stay inside 0 to 100 when the average sits near an end", async () => {
    listTop.mockResolvedValue([
      {
        id: "c1",
        name: "Contoso",
        applications: 3,
        score: 0,
        average_score: 0,
      },
    ]);
    const { viewport } = renderPhonePage(<CompaniesPage />);
    viewport.setPhone(false);

    const heading = await screen.findByRole("heading", {
      name: "What the Applika score means",
    });
    const card = heading.closest("section")!;
    expect(card).toHaveTextContent("Above average: 6 and up");
    expect(card).toHaveTextContent("Average: 0 to 5");
    expect(card).not.toHaveTextContent("Below average");
    expect(card).not.toHaveTextContent("-");
  });
});
