import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { InterviewTypesPage } from "./interview-types-page";
import { services } from "@/services/services";
import type {
  AdminInterviewType,
  AdminReportStageType,
} from "@/services/types/admin";
import { mockPhoneViewport } from "@/test/phone";
import { renderInPortuguese } from "@/test/portuguese";

/**
 * The admin "Interview types" tab (ADR-0029; R-021, R-022, R-023, R-024,
 * R-036, R-037): boards DeskAdminTypes / DeskAdminStages at md and up,
 * AdminTypes / AdminStages below. The list, the remap that saves at once
 * and says what changed, reorder, archive, restore, delete an unused row,
 * the New and Edit sheets (key from the English name, stage radios, topics
 * in both languages, at most 12), the system rows' locks, a refusal said
 * once in place on the phone, and Portuguese.
 */

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

vi.mock("@/services/services", () => ({
  services: {
    admin: {
      getInterviewTypes: vi.fn(),
      getReportStageTypes: vi.fn(),
      createInterviewType: vi.fn(),
      updateInterviewType: vi.fn(),
      archiveInterviewType: vi.fn(),
      restoreInterviewType: vi.fn(),
      deleteInterviewType: vi.fn(),
      reorderInterviewTypes: vi.fn(),
      createReportStageType: vi.fn(),
      updateReportStageType: vi.fn(),
      archiveReportStageType: vi.fn(),
      restoreReportStageType: vi.fn(),
      deleteReportStageType: vi.fn(),
      reorderReportStageTypes: vi.fn(),
    },
    timeline: { listInterviewTypes: vi.fn() },
  },
}));

const admin = vi.mocked(services.admin);

function type(
  key: string,
  name_en: string,
  name_pt_br: string,
  stage: string,
  events: number,
  over: Partial<AdminInterviewType> = {},
): AdminInterviewType {
  return {
    key,
    name_en,
    name_pt_br,
    sort_order: 0,
    is_system: false,
    archived: false,
    report_stage_type: stage,
    events,
    deletable: false,
    ...over,
  };
}

const TYPES: AdminInterviewType[] = [
  type("unknown", "Unknown", "Desconhecida", "other", 412, { is_system: true }),
  type(
    "initial_screening",
    "Initial screening",
    "Triagem inicial",
    "screening",
    980,
  ),
  type("technical", "Technical", "Técnica", "technical", 740),
  type(
    "pair_programming",
    "Pair programming",
    "Programação em par",
    "technical",
    0,
    {
      deletable: true,
    },
  ),
  type("cultural", "Cultural", "Cultural", "cultural", 210, { archived: true }),
  type("take_home", "Take-home", "Desafio para casa", "take_home", 160),
].map((row, index) => ({ ...row, sort_order: index + 1 }));

function stage(
  key: string,
  name_en: string,
  name_pt_br: string,
  topics: string[],
  pre_filled_by: string[],
  over: Partial<AdminReportStageType> = {},
): AdminReportStageType {
  return {
    key,
    name_en,
    name_pt_br,
    sort_order: 0,
    is_system: false,
    archived: false,
    topics: topics.map((label) => ({
      label_en: label,
      label_pt_br: `${label} (pt)`,
    })),
    pre_filled_by,
    reports: 0,
    deletable: pre_filled_by.length === 0,
    ...over,
  };
}

const STAGES: AdminReportStageType[] = [
  stage(
    "screening",
    "Screening",
    "Triagem",
    ["Background", "Salary"],
    ["initial_screening"],
  ),
  stage(
    "technical",
    "Technical",
    "Técnica",
    ["System design", "Algorithms", "Live coding", "SQL", "APIs", "Testing"],
    ["technical", "pair_programming"],
    { reports: 63, deletable: false },
  ),
  stage("cultural", "Cultural", "Cultural", ["Values"], ["cultural"]),
  stage("take_home", "Take-home", "Desafio para casa", [], ["take_home"]),
  stage("case_study", "Case study", "Estudo de caso", [], []),
  stage("panel", "Panel", "Painel", ["Presentation"], [], {
    archived: true,
    reports: 3,
    deletable: false,
  }),
  stage("other", "Other", "Outro", ["Background"], ["unknown"], {
    is_system: true,
    deletable: false,
  }),
].map((row, index) => ({ ...row, sort_order: index + 1 }));

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function renderTab(tab: "types" | "stages") {
  return render(<InterviewTypesPage tab={tab} />, { wrapper });
}

function refusal(code: string) {
  return Object.assign(new Error(code), {
    isAxiosError: true,
    response: { status: 409, data: { detail: code, code } },
  });
}

function typeRow(key: string) {
  return document.querySelector(
    `tr[data-slot="interview-type-row"][data-key="${key}"]`,
  ) as HTMLElement;
}

function stageRow(key: string) {
  return document.querySelector(
    `tr[data-slot="stage-type-row"][data-key="${key}"]`,
  ) as HTMLElement;
}

beforeEach(() => {
  for (const fn of Object.values(admin)) vi.mocked(fn).mockReset();
  admin.getInterviewTypes.mockResolvedValue(TYPES);
  admin.getReportStageTypes.mockResolvedValue(STAGES);
  admin.updateInterviewType.mockResolvedValue(TYPES[0]);
  admin.reorderInterviewTypes.mockResolvedValue();
  admin.archiveInterviewType.mockResolvedValue(TYPES[0]);
  admin.restoreInterviewType.mockResolvedValue(TYPES[0]);
  admin.deleteInterviewType.mockResolvedValue();
  admin.createInterviewType.mockResolvedValue(TYPES[0]);
  admin.updateReportStageType.mockResolvedValue(STAGES[0]);
  admin.createReportStageType.mockResolvedValue(STAGES[0]);
  admin.archiveReportStageType.mockResolvedValue(STAGES[0]);
  admin.deleteReportStageType.mockResolvedValue();
  admin.reorderReportStageTypes.mockResolvedValue();
  vi.mocked(services.timeline.listInterviewTypes).mockResolvedValue([]);
});

describe("Interview types tab at md and up (DeskAdminTypes)", () => {
  it("lists every type: name, key, Portuguese, stage, events and status", async () => {
    renderTab("types");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Interview types" }),
    ).toBeInTheDocument();
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());
    const technical = within(typeRow("technical"));
    expect(technical.getByRole("rowheader")).toHaveTextContent(
      "Technicaltechnical",
    );
    expect(technical.getByText("Técnica")).toBeInTheDocument();
    expect(technical.getByText("740")).toBeInTheDocument();
    expect(technical.getByText("Active")).toBeInTheDocument();
    expect(
      technical.getByRole("combobox", { name: "Report stage for Technical" }),
    ).toHaveValue("technical");
    expect(within(typeRow("unknown")).getByText("System")).toBeInTheDocument();
    expect(
      within(typeRow("pair_programming")).getByText("New"),
    ).toBeInTheDocument();
    expect(
      within(typeRow("cultural")).getByText("Archived"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("tab", { name: "Interview types" }),
    ).toHaveAttribute("aria-selected", "true");
    expect(
      screen.getByRole("tab", { name: "Report stage types" }),
    ).toHaveAttribute("href", "/admin/interview-types/stages");
  });

  it("offers only active stages, never None, and locks Unknown on Other (R-023)", async () => {
    renderTab("types");
    await waitFor(() => expect(typeRow("unknown")).not.toBeNull());

    const select = within(typeRow("technical")).getByRole("combobox");
    const options = within(select)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(options).toEqual([
      "Screening",
      "Technical",
      "Cultural",
      "Take-home",
      "Case study",
      "Other",
    ]);
    expect(within(typeRow("unknown")).getByRole("combobox")).toBeDisabled();
    expect(
      within(typeRow("unknown")).queryByRole("button", {
        name: /Archive|Delete/,
      }),
    ).toBeNull();
  });

  it("saves a remap at once and says what changed (R-021)", async () => {
    renderTab("types");
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());

    fireEvent.change(within(typeRow("take_home")).getByRole("combobox"), {
      target: { value: "technical" },
    });

    await waitFor(() =>
      expect(admin.updateInterviewType).toHaveBeenCalledWith("take_home", {
        report_stage_type: "technical",
      }),
    );
    expect(await screen.findByRole("status", {})).toHaveTextContent(
      "Take-home now pre-fills Technical. Reports already shared keep their stage.",
    );
  });

  it("reorders with the grip and the arrow keys (R-021, R-026)", async () => {
    const user = userEvent.setup();
    renderTab("types");
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());

    within(typeRow("technical"))
      .getByRole("button", { name: "Move Technical" })
      .focus();
    await user.keyboard("{ArrowDown}");

    await waitFor(() =>
      expect(admin.reorderInterviewTypes).toHaveBeenCalledWith([
        "unknown",
        "initial_screening",
        "pair_programming",
        "technical",
        "cultural",
        "take_home",
      ]),
    );
    expect(
      await screen.findByText("Technical moved to position 4."),
    ).toBeInTheDocument();
  });

  it("archives a used type, restores an archived one and deletes an unused one after confirming (R-024)", async () => {
    const user = userEvent.setup();
    renderTab("types");
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());

    expect(
      within(typeRow("technical")).queryByRole("button", { name: "Delete" }),
    ).toBeNull();
    await user.click(
      within(typeRow("technical")).getByRole("button", { name: "Archive" }),
    );
    await waitFor(() =>
      expect(admin.archiveInterviewType).toHaveBeenCalledWith("technical"),
    );

    await user.click(
      within(typeRow("cultural")).getByRole("button", { name: "Restore" }),
    );
    await waitFor(() =>
      expect(admin.restoreInterviewType).toHaveBeenCalledWith("cultural"),
    );

    await user.click(
      within(typeRow("pair_programming")).getByRole("button", {
        name: "Delete",
      }),
    );
    const dialog = await screen.findByRole("alertdialog");
    expect(
      within(dialog).getByText("Delete Pair programming?"),
    ).toBeInTheDocument();
    expect(admin.deleteInterviewType).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(admin.deleteInterviewType).toHaveBeenCalledWith(
        "pair_programming",
      ),
    );
  });

  it("creates a type: both names, the key from the English name, the stage (R-021, R-024)", async () => {
    const user = userEvent.setup();
    renderTab("types");
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());

    await user.click(
      screen.getByRole("button", { name: "+ New interview type" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "New interview type",
    });
    await user.type(
      within(dialog).getByLabelText(/Name in English/),
      "Café com Código!",
    );
    expect(within(dialog).getByLabelText(/^Key/)).toHaveValue(
      "cafe_com_codigo",
    );
    await user.click(within(dialog).getByRole("button", { name: "Create" }));
    expect(
      await within(dialog).findByText("Enter a name."),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText("Choose the stage it pre-fills."),
    ).toBeInTheDocument();
    expect(admin.createInterviewType).not.toHaveBeenCalled();

    await user.type(
      within(dialog).getByLabelText(/Name in Português/),
      "Café com código",
    );
    await user.click(within(dialog).getByRole("radio", { name: "Case study" }));
    await user.click(within(dialog).getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(admin.createInterviewType).toHaveBeenCalledWith({
        name_en: "Café com Código!",
        name_pt_br: "Café com código",
        report_stage_type: "case_study",
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("edits a type with its key fixed", async () => {
    const user = userEvent.setup();
    renderTab("types");
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());

    await user.click(
      within(typeRow("technical")).getByRole("button", { name: "Edit" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Edit interview type",
    });
    const english = within(dialog).getByLabelText(/Name in English/);
    await user.clear(english);
    await user.type(english, "Tech round");
    expect(within(dialog).getByLabelText(/^Key/)).toHaveValue("technical");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(admin.updateInterviewType).toHaveBeenCalledWith("technical", {
        name_en: "Tech round",
        name_pt_br: "Técnica",
        report_stage_type: "technical",
      }),
    );
  });
});

describe("Report stage types tab at md and up (DeskAdminStages)", () => {
  it("lists topics, who pre-fills, reports and the one action, Other last (R-022, R-023)", async () => {
    renderTab("stages");
    await waitFor(() => expect(stageRow("technical")).not.toBeNull());

    expect(
      screen.getByRole("heading", { level: 1, name: "Report stage types" }),
    ).toBeInTheDocument();
    const technical = within(stageRow("technical"));
    expect(
      technical.getByText("System design · Algorithms · Live coding"),
    ).toBeInTheDocument();
    expect(technical.getByText("+3")).toBeInTheDocument();
    expect(
      technical.getByText("Technical, Pair programming"),
    ).toBeInTheDocument();
    expect(technical.getByText("63")).toBeInTheDocument();
    const archive = technical.getByRole("button", { name: "Archive" });
    expect(archive).toHaveAttribute("aria-disabled", "true");
    expect(archive).toHaveAttribute(
      "title",
      "Pre-filled by Technical, Pair programming: remap first",
    );
    expect(
      within(stageRow("case_study")).getByRole("button", { name: "Delete" }),
    ).toBeInTheDocument();
    expect(
      within(stageRow("panel")).getByRole("button", { name: "Restore" }),
    ).toBeInTheDocument();
    expect(within(stageRow("other")).getByText("System")).toBeInTheDocument();
    expect(
      within(stageRow("other")).queryByRole("button", {
        name: /Archive|Delete|Restore/,
      }),
    ).toBeNull();
    const keys = [
      ...document.querySelectorAll('tr[data-slot="stage-type-row"]'),
    ].map((row) => row.getAttribute("data-key"));
    expect(keys.at(-1)).toBe("other");
  });

  it("hides archived rows under Active", async () => {
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("panel")).not.toBeNull());

    await user.click(screen.getByRole("button", { name: "Active" }));

    expect(stageRow("panel")).toBeNull();
    expect(stageRow("technical")).not.toBeNull();
  });

  it("edits the topics in English and Portuguese, at most 12 (R-022)", async () => {
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("technical")).not.toBeNull());

    await user.click(
      within(stageRow("technical")).getByRole("button", { name: "Edit" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Edit report stage type",
    });
    expect(
      within(dialog).getByText(
        "Pre-filled by Technical, Pair programming · 63 reports",
      ),
    ).toBeInTheDocument();
    expect(within(dialog).getByText(/^6 of 12\./)).toBeInTheDocument();
    const add = within(dialog).getByRole("button", { name: "+ Add topic" });
    for (let n = 0; n < 6; n += 1) await user.click(add);
    expect(within(dialog).getByText(/^12 of 12\./)).toBeInTheDocument();
    expect(add).toHaveAttribute("aria-disabled", "true");
    await user.click(add);
    expect(within(dialog).getAllByRole("listitem")).toHaveLength(12);

    for (let n = 12; n > 7; n -= 1) {
      await user.click(
        within(dialog).getByRole("button", { name: `Remove topic ${n}` }),
      );
    }
    await user.type(
      within(dialog).getByLabelText("Topic 7 in English"),
      "Debugging",
    );
    await user.type(
      within(dialog).getByLabelText("Topic 7 in Português"),
      "Depuração",
    );
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(admin.updateReportStageType).toHaveBeenCalled());
    const [key, data] = admin.updateReportStageType.mock.calls[0];
    expect(key).toBe("technical");
    expect(data.topics).toHaveLength(7);
    expect(data.topics?.[6]).toEqual({
      label_en: "Debugging",
      label_pt_br: "Depuração",
    });
    expect(data.topics?.[0]).toEqual({
      label_en: "System design",
      label_pt_br: "System design (pt)",
    });
  });

  it("refuses a topic with one label", async () => {
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("case_study")).not.toBeNull());

    await user.click(
      within(stageRow("case_study")).getByRole("button", { name: "Edit" }),
    );
    const dialog = await screen.findByRole("dialog");
    await user.click(
      within(dialog).getByRole("button", { name: "+ Add topic" }),
    );
    await user.type(
      within(dialog).getByLabelText("Topic 1 in English"),
      "Slides",
    );
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(
      await within(dialog).findByText(
        "Fill in both labels, or remove the topic.",
      ),
    ).toBeInTheDocument();
    expect(admin.updateReportStageType).not.toHaveBeenCalled();
  });
});

describe("Interview types tab below md (AdminTypes, AdminStages)", () => {
  it("draws one card per type with its stage select, count, New and the hint", async () => {
    mockPhoneViewport();
    renderTab("types");

    const card = await screen.findByText("Technical", {
      selector: ".ph-it-name",
    });
    const technical = within(card.closest("li") as HTMLElement);
    expect(
      technical.getByText("Técnica · technical · 740 events"),
    ).toBeInTheDocument();
    expect(technical.getByLabelText("Pre-fills")).toHaveValue("technical");
    expect(screen.getByText("6 types")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "+ New type" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Edit, reorder and archive from ⋯. Unknown is the system default and can't be archived.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("tab", { name: "Stage types" }),
    ).toBeInTheDocument();
  });

  it("moves a type down from ⋯ and says where it went", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("types");

    await user.click(
      await screen.findByRole("button", { name: "Edit Technical" }),
    );
    const sheet = await screen.findByRole("dialog", { name: "Technical" });
    await user.click(within(sheet).getByRole("button", { name: "Move down" }));

    await waitFor(() => expect(admin.reorderInterviewTypes).toHaveBeenCalled());
    expect(admin.reorderInterviewTypes.mock.calls[0][0].slice(2, 4)).toEqual([
      "pair_programming",
      "technical",
    ]);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Technical moved to position 4.",
    );
  });

  it("remaps from the card's select and says so", async () => {
    mockPhoneViewport();
    renderTab("types");
    const card = (
      await screen.findByText("Take-home", { selector: ".ph-it-name" })
    ).closest("li") as HTMLElement;

    fireEvent.change(within(card).getByLabelText("Pre-fills"), {
      target: { value: "case_study" },
    });

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Take-home now pre-fills Case study. Reports already shared keep their stage.",
    );
  });

  it("says a refused delete once, in place (ADM-1020)", async () => {
    mockPhoneViewport();
    admin.deleteInterviewType.mockRejectedValue(refusal("ADM-1020"));
    const user = userEvent.setup();
    renderTab("types");

    await user.click(
      await screen.findByRole("button", { name: "Edit Pair programming" }),
    );
    await user.click(
      within(
        await screen.findByRole("dialog", { name: "Pair programming" }),
      ).getByRole("button", { name: "Delete" }),
    );
    const confirm = await screen.findByRole("alertdialog");
    await user.click(within(confirm).getByRole("button", { name: "Delete" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This type is in use: archive it instead",
    );
  });

  it("creates a type in the New type sheet", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("types");

    await user.click(await screen.findByRole("button", { name: "+ New type" }));
    const sheet = await screen.findByRole("dialog", {
      name: "New interview type",
    });
    await user.type(
      within(sheet).getByLabelText(/Name in English/),
      "Pair coding",
    );
    await user.type(
      within(sheet).getByLabelText(/Name in Português/),
      "Código em par",
    );
    expect(within(sheet).getByLabelText(/^Key/)).toHaveValue("pair_coding");
    await user.click(within(sheet).getByRole("radio", { name: "Technical" }));
    await user.click(within(sheet).getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(admin.createInterviewType).toHaveBeenCalledWith({
        name_en: "Pair coding",
        name_pt_br: "Código em par",
        report_stage_type: "technical",
      }),
    );
  });

  it("lists stage types with topics and who pre-fills them; Other cannot be archived", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("stages");

    const technical = (
      await screen.findByText("Technical", { selector: ".ph-it-name" })
    ).closest("li") as HTMLElement;
    expect(
      within(technical).getByText(
        "6 topics: System design, Algorithms, Live coding…",
      ),
    ).toBeInTheDocument();
    expect(
      within(technical).getByText(
        "Pre-filled by Technical, Pair programming · 63 reports",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("6 active · 1 archived")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit Technical" }));
    const sheet = await screen.findByRole("dialog", { name: "Technical" });
    expect(
      within(sheet).getByRole("button", { name: "Archive" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(
      within(sheet).getByText(
        "Pre-filled by Technical, Pair programming: remap first",
      ),
    ).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Archive" }));
    expect(admin.archiveReportStageType).not.toHaveBeenCalled();
  });
});

describe("loading and failure (both widths)", () => {
  it("shows the loading state until both lists answer", async () => {
    admin.getReportStageTypes.mockReturnValue(new Promise(() => {}));
    renderTab("types");

    expect(
      await screen.findByRole("status", { name: "Loading interview types" }),
    ).toBeInTheDocument();
    expect(typeRow("technical")).toBeNull();
  });

  it("says a failed list and retries both", async () => {
    admin.getReportStageTypes.mockRejectedValueOnce(refusal("GEN-1005"));
    const user = userEvent.setup();
    renderTab("types");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Couldn't load the interview types");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));

    await waitFor(() => expect(typeRow("technical")).not.toBeNull());
    expect(admin.getReportStageTypes).toHaveBeenCalledTimes(2);
    expect(admin.getInterviewTypes).toHaveBeenCalledTimes(2);
  });

  it("says a failed list below md and retries both", async () => {
    mockPhoneViewport();
    admin.getInterviewTypes.mockRejectedValueOnce(refusal("GEN-1005"));
    const user = userEvent.setup();
    renderTab("stages");

    await user.click(await screen.findByRole("button", { name: "Try again" }));

    expect(
      await screen.findByText("Technical", { selector: ".ph-it-name" }),
    ).toBeInTheDocument();
    expect(admin.getInterviewTypes).toHaveBeenCalledTimes(2);
  });
});

describe("Interview types tab in Portuguese", () => {
  it("speaks Portuguese at md and up; names stay as the table has them", async () => {
    await renderInPortuguese(<InterviewTypesPage tab="types" />, { wrapper });

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Tipos de entrevista",
      }),
    ).toBeInTheDocument();
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());
    expect(
      screen.getByRole("columnheader", {
        name: "Etapa do relato que pré-preenche",
      }),
    ).toBeInTheDocument();
    expect(within(typeRow("unknown")).getByText("Sistema")).toBeInTheDocument();
    const options = within(within(typeRow("technical")).getByRole("combobox"))
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(options[0]).toBe("Triagem");
    expect(
      screen.getByRole("button", { name: "+ Novo tipo de entrevista" }),
    ).toBeInTheDocument();
  });

  it("speaks Portuguese below md", async () => {
    mockPhoneViewport();
    await renderInPortuguese(<InterviewTypesPage tab="stages" />, { wrapper });

    expect(
      await screen.findByText("6 ativos · 1 arquivado"),
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Tipos de etapa" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getAllByText("Nenhum tópico ainda")).toHaveLength(2);
  });
});
