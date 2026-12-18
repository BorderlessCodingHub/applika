import { QueryClient } from "@tanstack/react-query";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useCompanyProfile } from "@/hooks/use-company-reports";
import { renderPhonePage, renderPhoneScreen } from "@/test/phone-screens";
import type {
  CompanyProfile,
  CompanyReportsPage,
  PublishedReport,
} from "@/services/interfaces/i-company-service";
import type { MyFeature } from "@/services/types/features";

import { CompanyViewPage } from "./company-view-page";

const {
  getProfile,
  getMetrics,
  listReports,
  flagReport,
  getMine,
  stageTypes,
  getApplications,
  toast,
} = vi.hoisted(() => ({
  getProfile: vi.fn(),
  getMetrics: vi.fn(),
  listReports: vi.fn(),
  flagReport: vi.fn(),
  getMine: vi.fn(),
  stageTypes: vi.fn(),
  getApplications: vi.fn(),
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock("sonner", () => ({ toast }));

vi.mock("next/navigation", async () => {
  const mod = await import("@/test/navigation");
  return mod.navigationMock;
});

vi.mock("@/services/services", () => ({
  services: {
    companies: {
      getProfile: (...args: unknown[]) => getProfile(...args),
      getMetrics: (...args: unknown[]) => getMetrics(...args),
      listReports: (...args: unknown[]) => listReports(...args),
      flagReport: (...args: unknown[]) => flagReport(...args),
    },
    features: { getMine: () => getMine() },
    applications: { getApplications: () => getApplications() },
    timeline: { listReportStageTypes: () => stageTypes() },
    cycles: { getCycles: () => Promise.resolve([]) },
    users: { getAgenda: () => Promise.resolve([]) },
  },
}));

/** Open to every user (ADR-0033): no feature to hold. */
const NONE: MyFeature[] = [];

/** Reads the page's profile query beside it and says whether it failed. */
function ProfileProbe() {
  const { isError } = useCompanyProfile("c1");
  return <output data-testid="profile-probe" data-error={String(isError)} />;
}

const BELOW: CompanyProfile = {
  id: "c1",
  name: "Northwind Labs",
  url: "https://www.northwind.example/careers",
  enough_reports: false,
  min_authors: 3,
};

const ABOVE: CompanyProfile = {
  id: "c1",
  name: "Northwind Labs",
  url: "https://www.northwind.example/careers",
  enough_reports: true,
  min_authors: 3,
  report_count: 6,
  summary: {
    stages: [
      {
        stage_type: "screening",
        name_en: "Screening",
        name_pt_br: "Triagem",
        avg_difficulty: 2,
        reports: 2,
      },
      {
        stage_type: "technical",
        name_en: "Technical",
        name_pt_br: "Técnica",
        avg_difficulty: 3.8,
        reports: 3,
      },
    ],
    top_topics: [
      {
        label: "Design de sistemas",
        label_en: "System design",
        label_pt_br: "Design de sistemas",
        count: 4,
      },
      { label: "SQL", label_en: null, label_pt_br: null, count: 3 },
    ],
    outcomes: {
      denied_how: { email: 2, no_answer: 1 },
      feedback: { specific: 1, none: 2 },
      offer_how: { call: 1 },
    },
  },
};

function report(n: number, fields: Partial<PublishedReport> = {}) {
  return {
    public_id: `pub-${n}`,
    kind: "interview",
    stage_type: "technical",
    stage_type_name_en: "Technical",
    stage_type_name_pt_br: "Técnica",
    stage_name: null,
    topics: ["System design", "SQL"],
    difficulty: 4,
    notes: `Notes ${n}.`,
    how: null,
    feedback: null,
    negotiation: null,
    month: "2026-11",
    ...fields,
  } satisfies PublishedReport;
}

const STAGES = [
  {
    key: "screening",
    name_en: "Screening",
    name_pt_br: "Triagem",
    is_system: false,
    topics: [],
  },
  {
    key: "technical",
    name_en: "Technical",
    name_pt_br: "Técnica",
    is_system: false,
    topics: [],
  },
  {
    key: "final",
    name_en: "Final",
    name_pt_br: "Final",
    is_system: false,
    topics: [],
  },
  {
    key: "other",
    name_en: "Other",
    name_pt_br: "Outro",
    is_system: true,
    topics: [],
  },
];

function notFound() {
  return new AxiosError("Not Found", "404", undefined, undefined, {
    status: 404,
    statusText: "Not Found",
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { detail: "Not Found", code: "GEN-1001" },
  });
}

function notAnId() {
  return new AxiosError("Unprocessable", "422", undefined, undefined, {
    status: 422,
    statusText: "Unprocessable Entity",
    headers: {},
    config: { headers: new AxiosHeaders() },
    data: { detail: [], code: "GEN-1003" },
  });
}

const BELOW_PAGE: CompanyReportsPage = { enough_reports: false, items: [] };

/**
 * Below md the page opens on Overview: these cases read the Reports tab
 * (Radix tabs switch on mouse down).
 */
async function renderOnReports(
  options: Parameters<typeof renderPhoneScreen>[2] = { features: NONE },
) {
  const result = await renderPhoneScreen(
    "/companies/view",
    <CompanyViewPage />,
    options,
  );
  fireEvent.mouseDown(
    await screen.findByRole("tab", { name: /^(Reports|Relatos)/ }),
  );
  return result;
}

async function reportsSection() {
  const section = await screen.findByRole("region", {
    name: "Interview reports",
  });
  await waitFor(() =>
    expect(
      section.querySelectorAll('[data-slot="company-report"]').length,
    ).toBeGreaterThan(0),
  );
  return section;
}

/** Six reports in all: four, then two. A stage filter answers its own. */
function serveReports() {
  listReports.mockImplementation(
    (_id: string, params: { stage?: string; offset?: number }) => {
      let rows = [
        report(1),
        report(2, {
          kind: "denied",
          stage_type: null,
          stage_type_name_en: null,
          stage_type_name_pt_br: null,
          topics: [],
          how: "email",
          feedback: "specific",
          difficulty: 2,
          month: "2026-10",
        }),
        report(3),
        report(4, {
          stage_type: "screening",
          stage_type_name_en: "Screening",
          stage_type_name_pt_br: "Triagem",
          difficulty: 2,
        }),
        report(5),
        report(6, {
          stage_type: "other",
          stage_type_name_en: "Other",
          stage_type_name_pt_br: "Outro",
          stage_name: "Panel",
        }),
      ];
      if (params.stage === "outcomes") {
        rows = rows.filter((row) => row.kind !== "interview");
      } else if (params.stage) {
        rows = rows.filter(
          (row) => row.kind === "interview" && row.stage_type === params.stage,
        );
      }
      const offset = params.offset ?? 0;
      return Promise.resolve({
        enough_reports: true,
        items: rows.slice(offset, offset + 4),
        total: rows.length,
      } satisfies CompanyReportsPage);
    },
  );
}

beforeEach(async () => {
  getProfile.mockReset();
  listReports.mockReset();
  getMetrics.mockResolvedValue({ enough_data: false, min_users: 3 });
  flagReport.mockReset();
  toast.success.mockReset();
  toast.error.mockReset();
  getMine.mockResolvedValue(NONE);
  getApplications.mockResolvedValue([]);
  stageTypes.mockResolvedValue(STAGES);
  const { setLocation } = await import("@/test/navigation");
  setLocation("/companies/view?id=c1&app=a7");
});

describe("the company page below the floor", () => {
  it("says Not enough reports yet, with no count, no summary and no report (phone)", async () => {
    getProfile.mockResolvedValue(BELOW);
    await renderOnReports({
      features: NONE,
    });

    const phone = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="phone-company"]',
      );
      expect(node).not.toBeNull();
      return node!;
    });
    expect(
      within(phone).getByRole("heading", { level: 1, name: "Northwind Labs" }),
    ).toBeInTheDocument();
    expect(within(phone).getByText("Not enough reports yet")).toBeVisible();
    // The floor the API applies, in its words: not a number of the web's.
    expect(phone).toHaveTextContent(
      "Reports show once 3 different candidates have shared one here",
    );
    expect(phone).not.toHaveTextContent(/reports? from candidates/);
    expect(phone.querySelector('[data-slot="company-stages"]')).toBeNull();
    expect(listReports).not.toHaveBeenCalled();
    // The back bar returns to the application it came from.
    expect(screen.getByRole("link", { name: "Application" })).toHaveAttribute(
      "href",
      "/applications?focus=a7",
    );
  });

  it("says the same at md and up, under the trail back", async () => {
    getProfile.mockResolvedValue(BELOW);
    const { viewport } = renderPhonePage(<CompanyViewPage />, {
      features: NONE,
    });
    viewport.setPhone(false);

    const desk = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="company-desktop"]',
      );
      expect(node).not.toBeNull();
      return node!;
    });
    expect(within(desk).getByText("Not enough reports yet")).toBeVisible();
    expect(
      within(desk).getByRole("link", { name: "Applications" }),
    ).toHaveAttribute("href", "/applications?focus=a7");
  });

  it("reads in Portuguese", async () => {
    getProfile.mockResolvedValue({ ...BELOW, min_authors: 4 });
    await renderOnReports({
      features: NONE,
      locale: "pt-BR",
    });
    expect(
      await screen.findByText("Ainda não há relatos suficientes"),
    ).toBeVisible();
    expect(
      screen.getByRole("heading", { level: 2, name: "Relatos de entrevista" }),
    ).toBeInTheDocument();
    // Another floor from the API, another number in the sentence.
    expect(
      screen.getByText(/quando 4 candidatos diferentes compartilharem um aqui/),
    ).toBeInTheDocument();
  });
});

describe("the company page above the floor", () => {
  it("summarises, lists four at a time newest first, and filters by stage", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });

    const section = await screen.findByRole("region", {
      name: "Interview reports",
    });
    expect(section).toHaveTextContent("6 reports from candidates");
    expect(
      within(section).getByRole("img", {
        name: "Technical: 3.8 of 5 from 3 reports",
      }),
    ).toBeInTheDocument();
    expect(
      within(section).getByLabelText("System design: 4 reports"),
    ).toBeInTheDocument();
    expect(
      section.querySelector('[data-slot="company-ended"]'),
    ).toHaveTextContent(
      "How it ended: 3 denied (1 with specific feedback, 1 no answer) · 1 offer",
    );

    await waitFor(() =>
      expect(
        section.querySelectorAll('[data-slot="company-report"]'),
      ).toHaveLength(4),
    );
    const first = section.querySelector('[data-report="pub-1"]')!;
    expect(first).toHaveTextContent("Technical");
    expect(first).toHaveTextContent("Hard · 4/5");
    expect(first).toHaveTextContent("Nov 2026");
    expect(first).toHaveTextContent("System design · SQL");
    const denied = section.querySelector('[data-report="pub-2"]')!;
    expect(denied).toHaveTextContent("Denied");
    expect(denied).toHaveTextContent("Email · specific feedback · 2/5");
    expect(listReports).toHaveBeenLastCalledWith("c1", {
      offset: 0,
      limit: 4,
    });

    await user.click(
      within(section).getByRole("button", { name: "Show 2 more" }),
    );
    await waitFor(() =>
      expect(
        section.querySelectorAll('[data-slot="company-report"]'),
      ).toHaveLength(6),
    );
    expect(section.querySelector('[data-report="pub-6"]')).toHaveTextContent(
      "Panel",
    );
    expect(
      within(section).queryByRole("button", { name: /more/ }),
    ).not.toBeInTheDocument();

    const filters = within(section).getByRole("group", {
      name: "Filter reports by stage",
    });
    expect(
      within(filters)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["All", "Screening", "Technical", "Final", "Other", "Outcomes"]);

    await user.click(within(filters).getByRole("button", { name: "Outcomes" }));
    await waitFor(() =>
      expect(
        section.querySelectorAll('[data-slot="company-report"]'),
      ).toHaveLength(1),
    );
    expect(listReports).toHaveBeenLastCalledWith("c1", {
      stage: "outcomes",
      offset: 0,
      limit: 4,
    });

    await user.click(within(filters).getByRole("button", { name: "Final" }));
    expect(
      await within(section).findByText("No reports for this stage yet."),
    ).toBeVisible();
    expect(
      within(filters).getByRole("button", { name: "Final" }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("flags a report: one of five reasons, optional details, and it leaves the list", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    flagReport.mockResolvedValue(undefined);
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });
    const section = await screen.findByRole("region", {
      name: "Interview reports",
    });
    const card = await waitFor(() => {
      const node = section.querySelector<HTMLElement>('[data-report="pub-1"]');
      expect(node).not.toBeNull();
      return node!;
    });

    await user.click(
      within(card).getByRole("button", { name: "Report options" }),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "Flag this report",
    });
    expect(sheet).toHaveAccessibleDescription(
      "Technical · Nov 2026. Its author is not told who flagged it.",
    );
    const radios = within(sheet).getAllByRole("radio");
    expect(radios.map((radio) => radio.closest("label")?.textContent)).toEqual([
      "It names or identifies someone",
      "Offensive or abusive",
      "False or spam",
      "Not about this company",
      "Something else",
    ]);
    const send = within(sheet).getByRole("button", { name: "Send flag" });
    expect(send).toHaveAttribute("aria-disabled", "true");
    await user.click(send);
    expect(flagReport).not.toHaveBeenCalled();

    const details = within(sheet).getByRole("textbox", { name: /Details/ });
    expect(details).toHaveAttribute("maxLength", "500");
    await user.click(
      within(sheet).getByLabelText("It names or identifies someone"),
    );
    await user.type(details, "  The recruiter's name.  ");
    expect(send).toHaveAttribute("aria-disabled", "false");

    // The list after the flag no longer holds it.
    listReports.mockImplementation(() =>
      Promise.resolve({
        enough_reports: true,
        items: [report(3), report(5)],
        total: 5,
      }),
    );
    await user.click(send);

    expect(flagReport).toHaveBeenCalledWith("pub-1", {
      reason: "identifies",
      details: "The recruiter's name.",
    });
    await waitFor(() =>
      expect(
        screen.queryByRole("dialog", { name: "Flag this report" }),
      ).toBeNull(),
    );
    await waitFor(() =>
      expect(section.querySelector('[data-report="pub-1"]')).toBeNull(),
    );
    // The count keeps it (the floor never loses it): the profile read
    // again after the flag still says 6.
    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2));
    expect(section).toHaveTextContent("6 reports from candidates");
    expect(toast.success).toHaveBeenCalledTimes(1);
    // Its card is gone, ⋯ with it: focus goes to the section's heading.
    await waitFor(() =>
      expect(
        within(section).getByRole("heading", {
          level: 2,
          name: "Interview reports",
        }),
      ).toHaveFocus(),
    );
  });

  it("drops the count, the summary and the cards at once when a flag puts the company below the floor", async () => {
    // A, B and C one report each; the third flag hides C's (R-019): two
    // authors left. The list says so before the profile is read again.
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    flagReport.mockResolvedValue(undefined);
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });
    const section = await reportsSection();
    expect(section).toHaveTextContent("6 reports from candidates");

    listReports.mockResolvedValue(BELOW_PAGE);
    await user.click(
      within(
        section.querySelector<HTMLElement>('[data-report="pub-1"]')!,
      ).getByRole("button", { name: "Report options" }),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "Flag this report",
    });
    await user.click(within(sheet).getByLabelText("Offensive or abusive"));
    await user.click(within(sheet).getByRole("button", { name: "Send flag" }));

    expect(
      await within(section).findByText("Not enough reports yet"),
    ).toBeVisible();
    expect(section).not.toHaveTextContent(/reports? from candidates/);
    expect(section.querySelector('[data-slot="company-stages"]')).toBeNull();
    expect(section.querySelector('[data-slot="company-filters"]')).toBeNull();
    expect(
      section.querySelectorAll('[data-slot="company-report"]'),
    ).toHaveLength(0);
    expect(
      within(section).queryByText("No reports for this stage yet."),
    ).not.toBeInTheDocument();
    expect(section).toHaveAttribute("data-enough", "false");
    // The profile is read again too.
    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2));
  });

  it("says Not enough reports yet when a stage's list finds the company below the floor", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });
    const section = await reportsSection();
    // Meanwhile a report was removed elsewhere: two authors left.
    listReports.mockResolvedValue(BELOW_PAGE);
    getProfile.mockResolvedValue(BELOW);
    await user.click(within(section).getByRole("button", { name: "Outcomes" }));

    expect(
      await within(section).findByText("Not enough reports yet"),
    ).toBeVisible();
    expect(section).not.toHaveTextContent(/reports? from candidates/);
    expect(section.querySelector('[data-slot="company-stages"]')).toBeNull();
    // A filter change reads the profile again.
    expect(getProfile).toHaveBeenCalledTimes(2);
  });

  it("says Not enough reports yet when a later page finds the company below the floor", async () => {
    // Four on the first page; meanwhile a third flag hid a report, and Show
    // more finds two authors left.
    getProfile.mockResolvedValue(ABOVE);
    listReports.mockImplementation((_id: string, params: { offset?: number }) =>
      Promise.resolve(
        (params.offset ?? 0) === 0
          ? ({
              enough_reports: true,
              items: [report(1), report(2), report(3), report(4)],
              total: 6,
            } satisfies CompanyReportsPage)
          : BELOW_PAGE,
      ),
    );
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });
    const section = await reportsSection();
    await user.click(
      within(section).getByRole("button", { name: "Show 2 more" }),
    );

    expect(
      await within(section).findByText("Not enough reports yet"),
    ).toBeVisible();
    expect(listReports).toHaveBeenLastCalledWith("c1", {
      offset: 4,
      limit: 4,
    });
    expect(section).not.toHaveTextContent(/reports? from candidates/);
    expect(section.querySelector('[data-slot="company-stages"]')).toBeNull();
    expect(section.querySelector('[data-slot="company-filters"]')).toBeNull();
    expect(
      section.querySelectorAll('[data-slot="company-report"]'),
    ).toHaveLength(0);
    expect(section).toHaveAttribute("data-enough", "false");
  });

  it("keeps the page when the profile fails to read again on a chip tap", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
      extra: <ProfileProbe />,
    });
    const section = await reportsSection();
    getProfile.mockRejectedValue(new Error("Network Error"));
    await user.click(within(section).getByRole("button", { name: "Outcomes" }));

    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2));
    // The stage's list came after the failed read.
    await waitFor(() =>
      expect(
        screen
          .getByRole("region", { name: "Interview reports" })
          .querySelectorAll('[data-slot="company-report"]'),
      ).toHaveLength(1),
    );
    // The failed read has rendered: the probe reads the page's own query,
    // and re-renders with it, so a page it took would be gone by now.
    await waitFor(() =>
      expect(screen.getByTestId("profile-probe")).toHaveAttribute(
        "data-error",
        "true",
      ),
    );
    expect(
      screen.queryByText("Couldn't load this company's reports."),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Interview reports" }),
    ).toHaveTextContent("6 reports from candidates");
    expect(
      screen.getByRole("heading", { level: 1, name: "Northwind Labs" }),
    ).toBeInTheDocument();
  });

  it("gives focus back to Flag when the dialog is cancelled at md and up", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    const user = userEvent.setup();
    const { viewport } = renderPhonePage(<CompanyViewPage />, {
      features: NONE,
    });
    viewport.setPhone(false);
    const desk = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="company-desktop"]',
      );
      expect(node?.querySelector('[data-report="pub-1"]')).toBeTruthy();
      return node!;
    });
    const flag = within(
      desk.querySelector<HTMLElement>('[data-report="pub-1"]')!,
    ).getByRole("button", { name: "Flag" });

    await user.click(flag);
    const dialog = await screen.findByRole("dialog", {
      name: "Flag this report",
    });
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(flag).toHaveFocus();

    await user.click(flag);
    await screen.findByRole("dialog", { name: "Flag this report" });
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(flag).toHaveFocus();

    // Opened with the page itself focused (a mouse click on Safari or
    // Firefox for macOS focuses no button): the reports heading takes it.
    flag.blur();
    expect(document.activeElement).toBe(document.body);
    fireEvent.click(flag);
    await screen.findByRole("dialog", { name: "Flag this report" });
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(
      within(desk).getByRole("heading", {
        level: 2,
        name: "Interview reports",
      }),
    ).toHaveFocus();
  });

  it("says a refused flag once, inside the dialog, at md and up", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    flagReport.mockRejectedValue(
      new AxiosError("Not Found", "404", undefined, undefined, {
        status: 404,
        statusText: "Not Found",
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { detail: "Report not found", code: "EVT-1018" },
      }),
    );
    const user = userEvent.setup();
    const { viewport } = renderPhonePage(<CompanyViewPage />, {
      features: NONE,
    });
    viewport.setPhone(false);
    const desk = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="company-desktop"]',
      );
      expect(node?.querySelector('[data-report="pub-1"]')).toBeTruthy();
      return node!;
    });

    await user.click(
      within(
        desk.querySelector<HTMLElement>('[data-report="pub-1"]')!,
      ).getByRole("button", { name: "Flag" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Flag this report",
    });
    const listed = listReports.mock.calls.length;
    await user.click(within(dialog).getByLabelText("False or spam"));
    await user.click(within(dialog).getByRole("button", { name: "Send flag" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Report not found",
    );
    expect(flagReport).toHaveBeenCalledWith("pub-1", { reason: "false" });
    // Said once: one alert on the page, no toast.
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(toast.success).not.toHaveBeenCalled();
    expect(toast.error).not.toHaveBeenCalled();
    // Nobody can see it any more: the list and the profile are read again,
    // so the card that is gone leaves.
    await waitFor(() =>
      expect(listReports.mock.calls.length).toBeGreaterThan(listed),
    );
    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2));
  });

  it("says its own words when the flag fails with no words of the API's", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    flagReport.mockRejectedValue(new Error("Network Error"));
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
    });
    const section = await reportsSection();
    await user.click(
      within(
        section.querySelector<HTMLElement>('[data-report="pub-1"]')!,
      ).getByRole("button", { name: "Report options" }),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "Flag this report",
    });
    await user.click(within(sheet).getByLabelText("Something else"));
    await user.click(within(sheet).getByRole("button", { name: "Send flag" }));
    expect(await within(sheet).findByRole("alert")).toHaveTextContent(
      "Couldn't send the flag. Try again.",
    );
  });

  it("reads in Portuguese above the floor: the summary, the chips and Show more", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    await renderOnReports({
      features: NONE,
      locale: "pt-BR",
    });
    const section = await screen.findByRole("region", {
      name: "Relatos de entrevista",
    });
    await waitFor(() =>
      expect(
        section.querySelectorAll('[data-slot="company-report"]'),
      ).toHaveLength(4),
    );
    expect(section).toHaveTextContent(
      "6 relatos de candidatos · nunca mostra quem escreveu",
    );
    expect(
      within(section).getByRole("img", {
        name: "Técnica: 3,8 de 5 em 3 relatos",
      }),
    ).toBeInTheDocument();
    // A matched suggestion in the reader's language.
    expect(
      within(section).getByLabelText("Design de sistemas: 4 relatos"),
    ).toBeInTheDocument();
    expect(
      section.querySelector('[data-slot="company-ended"]'),
    ).toHaveTextContent(/^Como terminou:/);
    const filters = within(section).getByRole("group", {
      name: "Filtrar relatos por etapa",
    });
    expect(
      within(filters)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["Todos", "Triagem", "Técnica", "Final", "Outro", "Resultados"]);
    expect(
      within(section).getByRole("button", { name: "Mostrar mais 2" }),
    ).toBeInTheDocument();
    const denied = section.querySelector('[data-report="pub-2"]')!;
    expect(denied).toHaveTextContent("Recusa");
    expect(denied).toHaveTextContent("out. de 2026");
  });

  it("reads the flag sheet in Portuguese", async () => {
    getProfile.mockResolvedValue(ABOVE);
    serveReports();
    const user = userEvent.setup();
    await renderOnReports({
      features: NONE,
      locale: "pt-BR",
    });
    const section = await screen.findByRole("region", {
      name: "Relatos de entrevista",
    });
    const card = await waitFor(() => {
      const node = section.querySelector<HTMLElement>('[data-report="pub-1"]');
      expect(node).not.toBeNull();
      return node!;
    });
    await user.click(
      within(card).getByRole("button", { name: "Opções do relato" }),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "Sinalizar este relato",
    });
    expect(sheet).toHaveAccessibleDescription(
      "Técnica · nov. de 2026. O autor não fica sabendo quem sinalizou.",
    );
    expect(
      within(sheet)
        .getAllByRole("radio")
        .map((radio) => radio.closest("label")?.textContent),
    ).toEqual([
      "Cita ou identifica alguém",
      "Ofensivo ou abusivo",
      "Falso ou spam",
      "Não é sobre esta empresa",
      "Outro motivo",
    ]);
    expect(
      within(sheet).getByRole("textbox", { name: /Detalhes/ }),
    ).toHaveAttribute("placeholder", "Qualquer coisa que nos ajude a decidir.");
    expect(
      within(sheet).getByRole("button", { name: "Enviar sinalização" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(
      within(sheet).getByRole("button", { name: "Cancelar" }),
    ).toBeInTheDocument();
  });
});

describe("the company page's gate and address", () => {
  it("opens for a user with no feature at all (ADR-0033)", async () => {
    getMine.mockResolvedValue([]);
    getProfile.mockResolvedValue(BELOW);
    await renderPhoneScreen("/companies/view", <CompanyViewPage />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Northwind Labs" }),
    ).toBeVisible();
    expect(getProfile).toHaveBeenCalledWith("c1");
  });

  it("reads a private or unknown company like a mistyped address", async () => {
    getProfile.mockRejectedValue(notFound());
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
      client,
    });
    expect(await screen.findByText("Oops! Page not found")).toBeVisible();
    expect(document.querySelector('[data-slot="phone-company"]')).toBeNull();
  });

  it("reads an id that is not one (422) like a mistyped address, with no Try again", async () => {
    const { setLocation } = await import("@/test/navigation");
    setLocation("/companies/view?id=abc");
    getProfile.mockRejectedValue(notAnId());
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
      client,
    });
    expect(await screen.findByText("Oops! Page not found")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Try again" }),
    ).not.toBeInTheDocument();
  });
});

describe("the company's numbers (ADR-0032)", () => {
  it("shows the rates, the median days and each stage (phone)", async () => {
    getProfile.mockResolvedValue(BELOW);
    getMetrics.mockResolvedValue({
      enough_data: true,
      min_users: 3,
      response_rate: 0.67,
      median_days_to_reply: 4,
      offer_rate: 0.33,
      applications: 30,
      score: 49,
      average_score: 27,
      top_roles: [{ name: "Senior AI Engineer", applications: 18 }],
      stages: [
        {
          stage_type: "technical",
          name_en: "Technical",
          name_pt_br: "Técnica",
          rate: 0.5,
        },
      ],
    });
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });

    expect(await screen.findByText("67%")).toBeVisible();
    expect(screen.getByText("4 days")).toBeVisible();
    expect(screen.getByText("33%")).toBeVisible();
    expect(
      screen.getByRole("img", { name: "Technical: 50% of applications" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Based on 30 applications from Applika users"),
    ).toBeVisible();
    expect(screen.getByText("49")).toBeVisible();
    expect(screen.getByText("Above average")).toBeVisible();
    expect(screen.getByText("Senior AI Engineer")).toBeVisible();
    expect(screen.getByText("18 applications")).toBeVisible();
    expect(getMetrics).toHaveBeenCalledWith("c1");
  });

  it("says Not enough data yet below the floor", async () => {
    getProfile.mockResolvedValue(BELOW);
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });

    expect(await screen.findByText("Not enough data yet")).toBeVisible();
  });
});

const METRICS = {
  enough_data: true,
  min_users: 3,
  response_rate: 0.67,
  median_days_to_reply: 4,
  offer_rate: 0.33,
  applications: 30,
  score: 49,
  average_score: 27,
  top_roles: [{ name: "Senior AI Engineer", applications: 18 }],
  stages: [
    {
      stage_type: "technical",
      name_en: "Technical",
      name_pt_br: "Técnica",
      rate: 0.5,
    },
  ],
};

describe("the redesigned layout", () => {
  it("opens on Overview below md; Reports is a tab away, and the button goes there", async () => {
    getProfile.mockResolvedValue(ABOVE);
    getMetrics.mockResolvedValue(METRICS);
    serveReports();
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });

    const tabs = await screen.findByRole("tablist", {
      name: "Company sections",
    });
    const overview = within(tabs).getByRole("tab", { name: "Overview" });
    const reports = within(tabs).getByRole("tab", { name: "Reports · 6" });
    expect(overview).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("67%")).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Interview reports" }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Read the interview reports" }),
    );
    expect(reports).toHaveAttribute("aria-selected", "true");
    expect(
      await screen.findByRole("region", { name: "Interview reports" }),
    ).toBeVisible();
    expect(screen.getByText("67%")).not.toBeVisible();
  });

  it("puts focus on the Reports tab when the button's own panel hides", async () => {
    getProfile.mockResolvedValue(ABOVE);
    getMetrics.mockResolvedValue(METRICS);
    serveReports();
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });
    const user = userEvent.setup();

    const read = await screen.findByRole("button", {
      name: "Read the interview reports",
    });
    read.focus();
    await user.keyboard("{Enter}");

    const reports = screen.getByRole("tab", { name: "Reports · 6" });
    expect(reports).toHaveAttribute("aria-selected", "true");
    expect(read).not.toBeVisible();
    expect(reports).toHaveFocus();
    expect(document.body).not.toHaveFocus();
  });

  it("goes back to the search Today opened, when it was opened from there", async () => {
    getProfile.mockResolvedValue(BELOW);
    const { setLocation } = await import("@/test/navigation");
    setLocation("/companies/view?id=c1&from=today");
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });

    expect(
      await screen.findByRole("link", { name: "Companies" }),
    ).toHaveAttribute("href", "/companies?from=today");
  });

  it("names the application it came from, with the way back to it", async () => {
    getProfile.mockResolvedValue(BELOW);
    getApplications.mockResolvedValue([
      {
        id: "a7",
        company_id: "c1",
        company_name: "Northwind Labs",
        role: "Backend Engineer",
        application_date: "2026-11-12",
      },
    ]);
    await renderPhoneScreen("/companies/view", <CompanyViewPage />, {
      features: NONE,
    });

    const row = await screen.findByRole("link", { name: /Your application/ });
    expect(row).toHaveTextContent("Backend Engineer");
    expect(row).toHaveAttribute("href", "/applications?focus=a7");
  });

  it("puts the numbers in one row at md and up, the details beside the reports", async () => {
    getProfile.mockResolvedValue(ABOVE);
    getMetrics.mockResolvedValue(METRICS);
    serveReports();
    getApplications.mockResolvedValue([
      {
        id: "a7",
        company_id: "c1",
        company_name: "Northwind Labs",
        role: "Backend Engineer",
        application_date: "2026-11-12",
      },
    ]);
    const { viewport } = renderPhonePage(<CompanyViewPage />, {
      features: NONE,
    });
    viewport.setPhone(false);

    const desk = await waitFor(() => {
      const node = document.querySelector<HTMLElement>(
        '[data-slot="company-desktop"]',
      );
      expect(node).not.toBeNull();
      return node!;
    });
    expect(
      await within(desk).findByText(
        "Based on 30 applications from Applika users",
      ),
    ).toBeVisible();
    const summary = within(desk).getByRole("region", {
      name: "How applications go here",
    });
    expect(summary).toHaveTextContent("Applika score");
    expect(summary).toHaveTextContent("67%");
    expect(summary).toHaveTextContent("33%");
    const aside = within(desk).getByRole("complementary");
    expect(
      within(aside).getByRole("img", {
        name: "Technical: 50% of applications",
      }),
    ).toBeInTheDocument();
    expect(aside).toHaveTextContent("Senior AI Engineer");
    expect(
      await within(desk).findByRole("link", { name: "Open: Backend Engineer" }),
    ).toHaveAttribute("href", "/applications?focus=a7");
    // No tabs at md and up: the reports are on the page.
    expect(within(desk).queryByRole("tablist")).not.toBeInTheDocument();
    expect(
      within(desk).getByRole("region", { name: "Interview reports" }),
    ).toBeVisible();
  });
});
