import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { FlaggedReport } from "@/services/types/admin";
import { mockPhoneViewport } from "@/test/phone";
import { renderInPortuguese } from "@/test/portuguese";

import { FlaggedReportsPage } from "./flagged-reports-page";

const { getFlaggedReports, resolveFlaggedReport, toastSuccess, toastError } =
  vi.hoisted(() => ({
    getFlaggedReports: vi.fn(),
    resolveFlaggedReport: vi.fn(),
    toastSuccess: vi.fn(),
    toastError: vi.fn(),
  }));

vi.mock("@/services/services", () => ({
  services: {
    admin: {
      getFlaggedReports: (...args: unknown[]) => getFlaggedReports(...args),
      resolveFlaggedReport: (...args: unknown[]) =>
        resolveFlaggedReport(...args),
    },
  },
}));

vi.mock("sonner", () => ({
  toast: { success: toastSuccess, error: toastError, info: vi.fn() },
}));

function flagged(fields: Partial<FlaggedReport> = {}): FlaggedReport {
  return {
    public_id: "pub-1",
    kind: "interview",
    stage_type: "technical",
    stage_type_name_en: "Technical",
    stage_type_name_pt_br: "Técnica",
    stage_name: null,
    topics: ["System design"],
    difficulty: 4,
    notes: "The recruiter, Ana, was rude.",
    how: null,
    feedback: null,
    negotiation: null,
    month: "2026-11",
    company: { id: "c1", name: "Northwind Labs" },
    hidden: true,
    removed: false,
    flags: [
      {
        reason: "identifies",
        details: "Names the recruiter.",
        created_at: "2026-11-20T10:00:00Z",
        resolution: null,
      },
      {
        reason: "abusive",
        details: null,
        created_at: "2026-11-19T10:00:00Z",
        resolution: null,
      },
    ],
    ...fields,
  };
}

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <FlaggedReportsPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  getFlaggedReports.mockReset().mockResolvedValue([flagged()]);
  resolveFlaggedReport.mockReset();
  toastSuccess.mockReset();
  toastError.mockReset();
});

describe("admin Flagged reports at md and up (R-020)", () => {
  it("shows each report's company, content, reasons and details, never who", async () => {
    renderPage();

    expect(
      screen.getByRole("heading", { level: 1, name: "Flagged reports" }),
    ).toBeInTheDocument();
    const card = await screen.findByRole("article");
    expect(card).toHaveTextContent("Northwind Labs");
    expect(card).toHaveTextContent("Hidden");
    expect(card).toHaveTextContent("Technical");
    expect(card).toHaveTextContent("Hard · 4/5");
    expect(card).toHaveTextContent("Nov 2026");
    expect(card).toHaveTextContent("The recruiter, Ana, was rude.");
    expect(card).toHaveTextContent("2 flags");
    const flags = card.querySelectorAll('[data-slot="review-flag"]');
    expect(flags[0]).toHaveTextContent("It names or identifies someone");
    expect(flags[0]).toHaveTextContent("Names the recruiter.");
    expect(flags[1]).toHaveTextContent("Offensive or abusive");
    expect(getFlaggedReports).toHaveBeenCalledWith("open");
  });

  it("shows an offer's or a denial's outcome line as the company page's card does", async () => {
    getFlaggedReports.mockResolvedValue([
      flagged({
        public_id: "d",
        kind: "denied",
        stage_type: null,
        stage_type_name_en: null,
        stage_type_name_pt_br: null,
        topics: [],
        difficulty: 2,
        how: "email",
        feedback: "specific",
      }),
      flagged({
        public_id: "o",
        kind: "offer",
        stage_type: null,
        stage_type_name_en: null,
        stage_type_name_pt_br: null,
        topics: [],
        difficulty: 3,
        how: "call",
        negotiation: "some",
      }),
    ]);
    renderPage();
    const [denied, offer] = await screen.findAllByRole("article");
    expect(denied).toHaveTextContent("Denied");
    expect(denied.querySelector('[data-slot="report-meta"]')).toHaveTextContent(
      "Email · specific feedback · 2/5",
    );
    expect(offer.querySelector('[data-slot="report-meta"]')).toHaveTextContent(
      "Call · some room to negotiate · 3/5",
    );
  });

  it("filters Open, Hidden and All", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("article");

    const filters = screen.getByRole("group", { name: "Show" });
    await user.click(within(filters).getByRole("button", { name: "Hidden" }));
    await waitFor(() =>
      expect(getFlaggedReports).toHaveBeenLastCalledWith("hidden"),
    );
    getFlaggedReports.mockResolvedValue([]);
    await user.click(within(filters).getByRole("button", { name: "All" }));
    expect(
      await screen.findByText("Nobody has flagged a report yet."),
    ).toBeVisible();
  });

  it("restores a report, and removes one after asking", async () => {
    const user = userEvent.setup();
    resolveFlaggedReport.mockResolvedValue(flagged({ hidden: false }));
    renderPage();
    const card = await screen.findByRole("article");

    await user.click(within(card).getByRole("button", { name: "Restore" }));
    expect(resolveFlaggedReport).toHaveBeenCalledWith("pub-1", "restore");
    await waitFor(() =>
      expect(toastSuccess).toHaveBeenCalledWith(
        "Report restored: it shows on the company page again.",
      ),
    );

    await user.click(within(card).getByRole("button", { name: "Remove" }));
    const confirm = await screen.findByRole("alertdialog", {
      name: "Remove this report?",
    });
    // Asked first: nothing is removed until the admin confirms.
    expect(resolveFlaggedReport).not.toHaveBeenCalledWith("pub-1", "remove");
    await user.click(within(confirm).getByRole("button", { name: "Remove" }));
    expect(resolveFlaggedReport).toHaveBeenLastCalledWith("pub-1", "remove");
  });

  it("says its own words when a ruling fails with no words of the API's", async () => {
    const user = userEvent.setup();
    resolveFlaggedReport.mockRejectedValue(new Error("Network Error"));
    renderPage();
    const card = await screen.findByRole("article");
    await user.click(within(card).getByRole("button", { name: "Restore" }));
    await waitFor(() =>
      expect(toastError).toHaveBeenCalledWith(
        "Couldn't save the review. Try again.",
      ),
    );
  });

  it("offers no action once a report is restored or removed", async () => {
    getFlaggedReports.mockResolvedValue([
      flagged({
        public_id: "a",
        hidden: false,
        flags: [
          {
            reason: "false",
            details: null,
            created_at: "2026-11-20T10:00:00Z",
            resolution: "restore",
          },
        ],
      }),
      flagged({ public_id: "b", removed: true }),
    ]);
    renderPage();
    const cards = await screen.findAllByRole("article");
    expect(cards[0]).toHaveTextContent("Restored");
    expect(cards[1]).toHaveTextContent("Removed");
    expect(screen.queryByRole("button", { name: "Restore" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
  });
});

describe("admin Flagged reports below md", () => {
  it("says a refused ruling once, in place, and removes through the confirm sheet", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    resolveFlaggedReport.mockRejectedValue(
      new AxiosError("Conflict", "409", undefined, undefined, {
        status: 409,
        statusText: "Conflict",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: {
          detail: "This report's flags are already resolved",
          code: "ADM-1024",
        },
      }),
    );
    renderPage();

    const root = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="phone-admin-flagged-reports"]',
      );
      expect(node?.querySelector("article")).toBeTruthy();
      return node!;
    });
    expect(within(root).getByRole("radio", { name: "Open" })).toBeChecked();

    await user.click(within(root).getByRole("button", { name: "Remove" }));
    const sheet = await screen.findByRole("alertdialog", {
      name: "Remove this report?",
    });
    expect(resolveFlaggedReport).not.toHaveBeenCalled();
    await user.click(within(sheet).getByRole("button", { name: "Remove" }));
    expect(resolveFlaggedReport).toHaveBeenCalledWith("pub-1", "remove");
    expect(await within(root).findByRole("alert")).toHaveTextContent(
      "This report's flags are already resolved",
    );
    // Said once, in place: one alert, no toast.
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(toastSuccess).not.toHaveBeenCalled();
    expect(toastError).not.toHaveBeenCalled();
  });

  it("holds every row while one ruling runs", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    getFlaggedReports.mockResolvedValue([
      flagged({ public_id: "a" }),
      flagged({ public_id: "b" }),
    ]);
    resolveFlaggedReport.mockReturnValue(new Promise(() => {}));
    renderPage();
    const [first, second] = await screen.findAllByRole("article");
    await user.click(within(first).getByRole("button", { name: "Restore" }));
    for (const card of [first, second]) {
      for (const name of ["Restore", "Remove"]) {
        expect(within(card).getByRole("button", { name })).toHaveAttribute(
          "aria-disabled",
          "true",
        );
      }
    }
    await user.click(within(second).getByRole("button", { name: "Restore" }));
    expect(resolveFlaggedReport).toHaveBeenCalledTimes(1);
  });

  it("reads in Portuguese", async () => {
    mockPhoneViewport();
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    await renderInPortuguese(
      <QueryClientProvider client={client}>
        <FlaggedReportsPage />
      </QueryClientProvider>,
    );
    const card = await screen.findByRole("article");
    expect(card).toHaveTextContent("Oculto");
    expect(card).toHaveTextContent("Cita ou identifica alguém");
    expect(card).toHaveTextContent("2 sinalizações");
    expect(
      within(card).getByRole("button", { name: "Restaurar" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Abertos" })).toBeChecked();
  });
});
