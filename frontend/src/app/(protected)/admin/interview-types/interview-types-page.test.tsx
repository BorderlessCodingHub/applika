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
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { InterviewTypesPage } from "./interview-types-page";
import { useInterviewTypes } from "@/hooks/use-interview-types";
import { services } from "@/services/services";
import type {
  AdminInterviewType,
  AdminReportStageType,
} from "@/services/types/admin";
import { SEED_INTERVIEW_TYPE_ROWS } from "@/test/interview-types";
import { mockPhoneViewport } from "@/test/phone";
import { renderInPortuguese } from "@/test/portuguese";

/**
 * The admin "Interview types" tab (ADR-0029; R-021, R-022, R-023, R-024,
 * R-036, R-037): boards DeskAdminTypes / DeskAdminStages at md and up,
 * AdminTypes / AdminStages below. The list, the remap that saves at once
 * and says what changed, reorder, archive, restore, delete an unused row,
 * the New and Edit sheets (key from the English name, stage radios, topics
 * in both languages, at most 12), the system rows' locks, a refusal said
 * once in place on the phone, and Portuguese. Every user's catalog
 * (`useInterviewTypes`, mounted on every signed-in page) is mounted beside
 * the tab, so a write is seen reaching it.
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

/** Every signed-in page mounts the users' catalog (the agenda provider). */
function UsersCatalog() {
  useInterviewTypes();
  return null;
}

function Tab({ tab }: { tab: "types" | "stages" }) {
  return (
    <>
      <UsersCatalog />
      <InterviewTypesPage tab={tab} />
    </>
  );
}

function renderTab(tab: "types" | "stages") {
  return render(<Tab tab={tab} />, { wrapper });
}

/** The "Interview setup" switch: a nav of two links. */
function setupLink(name: string) {
  return within(
    screen.getByRole("navigation", { name: /Interview setup|Configuração/ }),
  ).getByRole("link", { name });
}

function stageKeys() {
  return [...document.querySelectorAll('tr[data-slot="stage-type-row"]')].map(
    (row) => row.getAttribute("data-key"),
  );
}

/**
 * The stage types as the API keeps them: a reorder puts the keys sent
 * first, the rest after, and `other` always last (ReorderReportStageTypes).
 */
function serveStageOrder(initial: AdminReportStageType[]) {
  let rows = initial;
  admin.getReportStageTypes.mockImplementation(async () => rows);
  admin.reorderReportStageTypes.mockImplementation(async (keys: string[]) => {
    const byKey = new Map(rows.map((row) => [row.key, row]));
    const order = [
      ...keys,
      ...rows.map((row) => row.key).filter((key) => !keys.includes(key)),
    ].filter((key) => key !== "other");
    rows = [...order, "other"].map((key, index) => ({
      ...byKey.get(key)!,
      sort_order: index + 1,
    }));
  });
}

/** Case study, used by 2 reports and pre-filled by nothing: Archive, unlocked. */
const STAGES_WITH_REPORTED_CASE_STUDY = () =>
  STAGES.map((row) =>
    row.key === "case_study" ? { ...row, reports: 2, deletable: false } : row,
  );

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
  vi.mocked(toast.error).mockClear();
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
  vi.mocked(services.timeline.listInterviewTypes).mockReset();
  vi.mocked(services.timeline.listInterviewTypes).mockResolvedValue([
    ...SEED_INTERVIEW_TYPE_ROWS,
  ]);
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
    expect(setupLink("Interview types")).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(setupLink("Report stage types")).toHaveAttribute(
      "href",
      "/admin/interview-types/stages",
    );
    expect(setupLink("Report stage types")).not.toHaveAttribute("aria-current");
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
    expect(within(typeRow("unknown")).getByRole("combobox")).toHaveValue(
      "other",
    );
    expect(
      within(typeRow("unknown")).queryByRole("button", {
        name: /Archive|Delete/,
      }),
    ).toBeNull();
  });

  it("saves a remap at once and says what changed (R-021)", async () => {
    renderTab("types");
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());
    await waitFor(() =>
      expect(services.timeline.listInterviewTypes).toHaveBeenCalledTimes(1),
    );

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
    // Every user's picker asks again (PRD 0024: at once).
    expect(services.timeline.listInterviewTypes).toHaveBeenCalledTimes(2);
  });

  it("keeps the select on the new stage until the list is back", async () => {
    const remapped = TYPES.map((row) =>
      row.key === "take_home"
        ? { ...row, report_stage_type: "technical" }
        : row,
    );
    let land: (rows: AdminInterviewType[]) => void = () => {};
    admin.getInterviewTypes.mockResolvedValueOnce(TYPES).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          land = resolve;
        }),
    );
    renderTab("types");
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());
    const select = () => within(typeRow("take_home")).getByRole("combobox");

    fireEvent.change(select(), { target: { value: "technical" } });

    await waitFor(() =>
      expect(admin.getInterviewTypes).toHaveBeenCalledTimes(2),
    );
    expect(admin.updateInterviewType).toHaveBeenCalledTimes(1);
    // The PATCH answered; the list has not: the select holds the new stage.
    expect(select()).toHaveValue("technical");
    expect(screen.queryByRole("status")).toBeNull();

    land(remapped);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Take-home now pre-fills Technical.",
    );
    expect(select()).toHaveValue("technical");
  });

  it("settles each remap on its own while others are in flight", async () => {
    // The API: each PATCH waits for the test; an accepted one changes the list.
    let rows = TYPES;
    admin.getInterviewTypes.mockImplementation(async () => rows);
    const answers: { accept: () => void; refuse: (error: unknown) => void }[] =
      [];
    admin.updateInterviewType.mockImplementation(
      (key, data) =>
        new Promise((resolve, reject) => {
          answers.push({
            accept: () => {
              rows = rows.map((row) =>
                row.key === key ? { ...row, ...data } : row,
              );
              resolve(rows.find((row) => row.key === key)!);
            },
            refuse: reject,
          });
        }),
    );
    renderTab("types");
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());
    const select = (key: string) => within(typeRow(key)).getByRole("combobox");

    fireEvent.change(select("take_home"), { target: { value: "case_study" } });
    fireEvent.change(select("technical"), { target: { value: "cultural" } });
    fireEvent.change(select("initial_screening"), {
      target: { value: "technical" },
    });
    await waitFor(() => expect(answers).toHaveLength(3));

    // The first answers while two are in flight: it says so.
    answers[0].accept();
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Take-home now pre-fills Case study.",
    );
    expect(select("take_home")).toHaveValue("case_study");

    // The second is refused: its select goes back to the saved stage.
    answers[1].refuse(refusal("ADM-1021"));
    await waitFor(() => expect(select("technical")).toHaveValue("technical"));
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(select("initial_screening")).toHaveValue("technical");

    answers[2].accept();
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Initial screening now pre-fills Technical.",
      ),
    );
    expect(select("take_home")).toHaveValue("case_study");
    expect(select("initial_screening")).toHaveValue("technical");
  });

  it("reorders with the grip's arrow keys (R-021, R-026)", async () => {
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

  it("reorders by dragging a row onto another", async () => {
    renderTab("types");
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());
    const dataTransfer = { effectAllowed: "", dropEffect: "" };

    fireEvent.dragStart(typeRow("take_home"), { dataTransfer });
    fireEvent.dragOver(typeRow("initial_screening"), { dataTransfer });
    fireEvent.drop(typeRow("initial_screening"), { dataTransfer });

    await waitFor(() =>
      expect(admin.reorderInterviewTypes).toHaveBeenCalledWith([
        "unknown",
        "take_home",
        "initial_screening",
        "technical",
        "pair_programming",
        "cultural",
      ]),
    );
    expect(
      await screen.findByText("Take-home moved to position 2."),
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
    // Each invalid field is described by its own message.
    await user.click(within(dialog).getByRole("button", { name: "Create" }));
    expect(
      await within(dialog).findByLabelText(/Name in English/),
    ).toHaveAccessibleDescription("Enter a name.");
    expect(
      within(dialog).getByLabelText(/Name in Português/),
    ).toHaveAccessibleDescription("Enter a name.");
    expect(
      within(dialog).getByRole("group", { name: /Report stage it pre-fills/ }),
    ).toHaveAccessibleDescription(/^Choose the stage it pre-fills\. /);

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
    expect(
      within(dialog).getByLabelText(/Name in English/),
    ).not.toHaveAttribute("aria-describedby");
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
    // The new type reaches every user's picker at once (PRD 0024).
    expect(services.timeline.listInterviewTypes).toHaveBeenCalledTimes(2);
    expect(admin.getInterviewTypes).toHaveBeenCalledTimes(2);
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
  it("lists topics, who pre-fills, reports and the one action; Other has none (R-022, R-023)", async () => {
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
    expect(setupLink("Report stage types")).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("creates a stage type with its names and topics (R-022)", async () => {
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("technical")).not.toBeNull());

    await user.click(screen.getByRole("button", { name: "+ New stage type" }));
    const dialog = await screen.findByRole("dialog", {
      name: "New report stage type",
    });
    expect(
      within(dialog).getByText(
        "Reports can be filed under it as soon as it exists. It joins the list before Other.",
      ),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Create" }));
    expect(
      await within(dialog).findByLabelText(/Name in English/),
    ).toHaveAccessibleDescription("Enter a name.");
    expect(
      within(dialog).getByLabelText(/Name in Português/),
    ).toHaveAccessibleDescription("Enter a name.");
    expect(admin.createReportStageType).not.toHaveBeenCalled();
    await user.type(
      within(dialog).getByLabelText(/Name in English/),
      "Panel interview",
    );
    await user.type(
      within(dialog).getByLabelText(/Name in Português/),
      "Entrevista em painel",
    );
    expect(within(dialog).getByLabelText(/^Key/)).toHaveValue(
      "panel_interview",
    );
    await user.click(
      within(dialog).getByRole("button", { name: "+ Add topic" }),
    );
    await user.type(
      within(dialog).getByLabelText("Topic 1 in English"),
      "Presentation",
    );
    await user.type(
      within(dialog).getByLabelText("Topic 1 in Português"),
      "Apresentação",
    );
    await user.click(within(dialog).getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(admin.createReportStageType).toHaveBeenCalledWith({
        name_en: "Panel interview",
        name_pt_br: "Entrevista em painel",
        topics: [{ label_en: "Presentation", label_pt_br: "Apresentação" }],
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Panel interview created.",
    );
  });

  it("renames a stage type with its key fixed (R-022)", async () => {
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("technical")).not.toBeNull());

    await user.click(
      within(stageRow("technical")).getByRole("button", { name: "Edit" }),
    );
    const dialog = await screen.findByRole("dialog", {
      name: "Edit report stage type",
    });
    const english = within(dialog).getByLabelText(/Name in English/);
    await user.clear(english);
    await user.type(english, "Tech round");
    expect(within(dialog).getByLabelText(/^Key/)).toHaveValue("technical");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(admin.updateReportStageType).toHaveBeenCalled());
    const [key, data] = admin.updateReportStageType.mock.calls[0];
    expect(key).toBe("technical");
    expect(data).toMatchObject({
      name_en: "Tech round",
      name_pt_br: "Técnica",
    });
    expect(data.topics).toHaveLength(6);
  });

  it("reorders with the grip, never past Other, and Other stays last (R-023)", async () => {
    serveStageOrder(STAGES);
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("panel")).not.toBeNull());

    // Panel sits just above Other: it cannot go down past it.
    within(stageRow("panel"))
      .getByRole("button", { name: "Move Panel" })
      .focus();
    await user.keyboard("{ArrowDown}");
    // Other's grip is locked: it cannot go up.
    const otherGrip = within(stageRow("other")).getByRole("button", {
      name: "Move Other",
    });
    expect(otherGrip).toHaveAttribute("aria-disabled", "true");
    otherGrip.focus();
    await user.keyboard("{ArrowUp}");
    // Case study goes down one: the order sent leaves Other out.
    within(stageRow("case_study"))
      .getByRole("button", { name: "Move Case study" })
      .focus();
    await user.keyboard("{ArrowDown}");

    await waitFor(() =>
      expect(admin.reorderReportStageTypes).toHaveBeenCalledTimes(1),
    );
    expect(admin.reorderReportStageTypes).toHaveBeenCalledWith([
      "screening",
      "technical",
      "cultural",
      "take_home",
      "panel",
      "case_study",
    ]);
    expect(
      await screen.findByText("Case study moved to position 6."),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(stageKeys()).toEqual([
        "screening",
        "technical",
        "cultural",
        "take_home",
        "panel",
        "case_study",
        "other",
      ]),
    );
  });

  it("archives a stage type nothing pre-fills (R-022)", async () => {
    admin.getReportStageTypes.mockResolvedValue(
      STAGES_WITH_REPORTED_CASE_STUDY(),
    );
    const user = userEvent.setup();
    renderTab("stages");
    await waitFor(() => expect(stageRow("case_study")).not.toBeNull());

    const archive = within(stageRow("case_study")).getByRole("button", {
      name: "Archive",
    });
    expect(archive).not.toHaveAttribute("aria-disabled");
    await user.click(archive);

    await waitFor(() =>
      expect(admin.archiveReportStageType).toHaveBeenCalledWith("case_study"),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Case study archived.",
    );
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

  it("refuses a topic with one label, each label described by its own error", async () => {
    const both = "Fill in both labels, or remove the topic.";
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
    const english = within(dialog).getByLabelText("Topic 1 in English");
    const portuguese = within(dialog).getByLabelText("Topic 1 in Português");
    await user.type(english, "Slides");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(await within(dialog).findByText(both)).toBeInTheDocument();
    expect(portuguese).toHaveAccessibleDescription(both);
    expect(english).not.toHaveAttribute("aria-invalid");
    expect(admin.updateReportStageType).not.toHaveBeenCalled();

    // Two labels, two errors: each input names its own.
    fireEvent.change(english, { target: { value: "" } });
    fireEvent.change(portuguese, { target: { value: "x".repeat(41) } });
    await waitFor(() =>
      expect(portuguese).toHaveAccessibleDescription(
        "Use at most 40 characters.",
      ),
    );
    expect(english).toHaveAccessibleDescription(both);

    // The same error on both is said once, and describes both.
    fireEvent.change(portuguese, { target: { value: "" } });
    await waitFor(() => expect(portuguese).toHaveAccessibleDescription(both));
    expect(english).toHaveAccessibleDescription(both);
    expect(within(dialog).getAllByText(both)).toHaveLength(1);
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
    expect(setupLink("Stage types")).toHaveAttribute(
      "href",
      "/admin/interview-types/stages",
    );
    expect(setupLink("Interview types")).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("moves a type down from ⋯ and says where it went", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("types");

    await user.click(
      await screen.findByRole("button", { name: "Actions for Technical" }),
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
    await waitFor(() =>
      expect(services.timeline.listInterviewTypes).toHaveBeenCalledTimes(1),
    );

    fireEvent.change(within(card).getByLabelText("Pre-fills"), {
      target: { value: "case_study" },
    });

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Take-home now pre-fills Case study. Reports already shared keep their stage.",
    );
    expect(admin.updateInterviewType).toHaveBeenCalledWith("take_home", {
      report_stage_type: "case_study",
    });
    expect(services.timeline.listInterviewTypes).toHaveBeenCalledTimes(2);
  });

  it("says a refused delete once, in place (ADM-1020)", async () => {
    mockPhoneViewport();
    admin.deleteInterviewType.mockRejectedValue(refusal("ADM-1020"));
    const user = userEvent.setup();
    renderTab("types");

    await user.click(
      await screen.findByRole("button", {
        name: "Actions for Pair programming",
      }),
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
    // Said once: in place, never also as a toast.
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(toast.error).not.toHaveBeenCalled();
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

  it("lists stage types with topics and who pre-fills them; a pre-filled one cannot be archived", async () => {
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

    await user.click(
      screen.getByRole("button", { name: "Actions for Technical" }),
    );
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

  it("Other cannot be archived, deleted or moved (R-023)", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("stages");

    await user.click(
      await screen.findByRole("button", { name: "Actions for Other" }),
    );
    const sheet = await screen.findByRole("dialog", { name: "Other" });

    expect(within(sheet).getByRole("button", { name: "Edit" })).toBeVisible();
    expect(
      within(sheet).queryByRole("button", {
        name: /Archive|Delete|Restore|Move up|Move down/,
      }),
    ).toBeNull();
  });

  it("creates a stage type in the New stage type sheet (R-022)", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("stages");

    await user.click(
      await screen.findByRole("button", { name: "+ New stage type" }),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "New report stage type",
    });
    await user.type(
      within(sheet).getByLabelText(/Name in English/),
      "Case interview",
    );
    await user.type(
      within(sheet).getByLabelText(/Name in Português/),
      "Entrevista de caso",
    );
    expect(within(sheet).getByLabelText(/^Key/)).toHaveValue("case_interview");
    await user.click(
      within(sheet).getByRole("button", { name: "+ Add topic" }),
    );
    await user.type(within(sheet).getByLabelText("Topic 1 in English"), "Math");
    await user.type(
      within(sheet).getByLabelText("Topic 1 in Português"),
      "Matemática",
    );
    await user.click(within(sheet).getByRole("button", { name: "Create" }));

    await waitFor(() =>
      expect(admin.createReportStageType).toHaveBeenCalledWith({
        name_en: "Case interview",
        name_pt_br: "Entrevista de caso",
        topics: [{ label_en: "Math", label_pt_br: "Matemática" }],
      }),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Case interview created.",
    );
  });

  it("renames a stage type from ⋯ → Edit (R-022)", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    renderTab("stages");

    await user.click(
      await screen.findByRole("button", { name: "Actions for Cultural" }),
    );
    await user.click(
      within(await screen.findByRole("dialog", { name: "Cultural" })).getByRole(
        "button",
        { name: "Edit" },
      ),
    );
    const sheet = await screen.findByRole("dialog", {
      name: "Edit report stage type",
    });
    const portuguese = within(sheet).getByLabelText(/Name in Português/);
    await user.clear(portuguese);
    await user.type(portuguese, "Fit cultural");
    expect(within(sheet).getByLabelText(/^Key/)).toHaveValue("cultural");
    await user.click(within(sheet).getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(admin.updateReportStageType).toHaveBeenCalledWith("cultural", {
        name_en: "Cultural",
        name_pt_br: "Fit cultural",
        topics: [{ label_en: "Values", label_pt_br: "Values (pt)" }],
      }),
    );
  });

  it("moves a stage type from ⋯, never past Other (R-023)", async () => {
    mockPhoneViewport();
    serveStageOrder(STAGES);
    const user = userEvent.setup();
    renderTab("stages");

    // Panel sits just above Other: Move down is off.
    await user.click(
      await screen.findByRole("button", { name: "Actions for Panel" }),
    );
    const panel = await screen.findByRole("dialog", { name: "Panel" });
    const down = within(panel).getByRole("button", { name: "Move down" });
    expect(down).toHaveAttribute("aria-disabled", "true");
    await user.click(down);
    await user.click(within(panel).getByRole("button", { name: "Close" }));

    await user.click(
      await screen.findByRole("button", { name: "Actions for Case study" }),
    );
    await user.click(
      within(
        await screen.findByRole("dialog", { name: "Case study" }),
      ).getByRole("button", { name: "Move down" }),
    );

    await waitFor(() =>
      expect(admin.reorderReportStageTypes).toHaveBeenCalledTimes(1),
    );
    expect(admin.reorderReportStageTypes).toHaveBeenCalledWith([
      "screening",
      "technical",
      "cultural",
      "take_home",
      "panel",
      "case_study",
    ]);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Case study moved to position 6.",
    );
    await waitFor(() => {
      const cards = [
        ...document.querySelectorAll('li[data-slot="stage-type-card"]'),
      ].map((card) => card.getAttribute("data-key"));
      expect(cards.slice(-3)).toEqual(["panel", "case_study", "other"]);
    });
  });

  it("archives a stage type nothing pre-fills, from ⋯ (R-022)", async () => {
    mockPhoneViewport();
    admin.getReportStageTypes.mockResolvedValue(
      STAGES_WITH_REPORTED_CASE_STUDY(),
    );
    const user = userEvent.setup();
    renderTab("stages");

    await user.click(
      await screen.findByRole("button", { name: "Actions for Case study" }),
    );
    const archive = within(
      await screen.findByRole("dialog", { name: "Case study" }),
    ).getByRole("button", { name: "Archive" });
    expect(archive).not.toHaveAttribute("aria-disabled");
    await user.click(archive);

    await waitFor(() =>
      expect(admin.archiveReportStageType).toHaveBeenCalledWith("case_study"),
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Case study archived.",
    );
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
    await renderInPortuguese(<Tab tab="types" />, { wrapper });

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
    await renderInPortuguese(<Tab tab="stages" />, { wrapper });

    expect(
      await screen.findByText("6 ativos · 1 arquivado"),
    ).toBeInTheDocument();
    expect(setupLink("Tipos de etapa")).toHaveAttribute("aria-current", "page");
    expect(screen.getAllByText("Nenhum tópico ainda")).toHaveLength(2);
  });

  it("writes the New and Edit interview type dialogs in Portuguese", async () => {
    const user = userEvent.setup();
    await renderInPortuguese(<Tab tab="types" />, { wrapper });
    await waitFor(() => expect(typeRow("technical")).not.toBeNull());

    await user.click(
      screen.getByRole("button", { name: "+ Novo tipo de entrevista" }),
    );
    const created = await screen.findByRole("dialog", {
      name: "Novo tipo de entrevista",
    });
    expect(
      within(created).getByText(
        "Os usuários o escolhem num evento de entrevista. Ele entra no fim da lista; arraste para reordenar.",
      ),
    ).toBeInTheDocument();
    expect(within(created).getByLabelText(/Nome em inglês/)).toBeVisible();
    expect(within(created).getByLabelText(/Nome em português/)).toBeVisible();
    expect(
      within(created).getByLabelText(/^Chave/),
    ).toHaveAccessibleDescription(
      "Feita a partir do nome em inglês. A API e o servidor MCP a enviam; ela não muda depois que o tipo é criado.",
    );
    expect(
      within(created).getByRole("group", {
        name: /Etapa do relato que pré-preenche/,
      }),
    ).toBeVisible();
    expect(
      within(created).getByRole("radio", { name: "Estudo de caso" }),
    ).toBeInTheDocument();
    expect(
      within(created).getByText("Só os tipos de etapa ativos aparecem."),
    ).toBeInTheDocument();
    await user.click(within(created).getByRole("button", { name: "Criar" }));
    expect(
      await within(created).findAllByText("Informe um nome."),
    ).toHaveLength(2);
    expect(
      within(created).getByText("Escolha a etapa que ele pré-preenche."),
    ).toBeInTheDocument();
    await user.click(within(created).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await user.click(
      within(typeRow("technical")).getByRole("button", { name: "Editar" }),
    );
    const edited = await screen.findByRole("dialog", {
      name: "Editar tipo de entrevista",
    });
    expect(
      within(edited).getByText(
        "740 eventos o usam. Renomeá-lo muda o nome em todo lugar, eventos passados incluídos.",
      ),
    ).toBeInTheDocument();
    expect(within(edited).getByLabelText(/^Chave/)).toHaveAccessibleDescription(
      "Definida quando o tipo é criado. A API e o servidor MCP a enviam; ela nunca muda.",
    );
    expect(
      within(edited).getByRole("button", { name: "Salvar" }),
    ).toBeInTheDocument();
  });

  it("writes the New and Edit report stage type dialogs in Portuguese", async () => {
    const user = userEvent.setup();
    await renderInPortuguese(<Tab tab="stages" />, { wrapper });
    await waitFor(() => expect(stageRow("technical")).not.toBeNull());

    await user.click(
      screen.getByRole("button", { name: "+ Novo tipo de etapa" }),
    );
    const created = await screen.findByRole("dialog", {
      name: "Novo tipo de etapa do relato",
    });
    expect(
      within(created).getByText(
        "Os relatos podem ser registrados nele assim que existir. Ele entra na lista antes de Outro.",
      ),
    ).toBeInTheDocument();
    expect(
      within(created).getByRole("group", { name: "Tópicos sugeridos" }),
    ).toBeVisible();
    await user.click(
      within(created).getByRole("button", { name: "+ Adicionar tópico" }),
    );
    expect(
      within(created).getByText(
        "1 de 12. Mostrados nesta ordem como chips no relato; os usuários ainda podem digitar os seus.",
      ),
    ).toBeInTheDocument();
    await user.type(
      within(created).getByLabelText("Tópico 1 em inglês"),
      "Slides",
    );
    await user.click(within(created).getByRole("button", { name: "Criar" }));
    const topicError = await within(created).findByText(
      "Preencha os dois rótulos ou remova o tópico.",
    );
    expect(
      within(created).getByLabelText("Tópico 1 em português"),
    ).toHaveAccessibleDescription(topicError.textContent ?? "");
    expect(
      within(created).getByText("Salvar muda os chips só dos relatos novos."),
    ).toBeInTheDocument();
    expect(admin.createReportStageType).not.toHaveBeenCalled();
    await user.click(within(created).getByRole("button", { name: "Cancelar" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await user.click(
      within(stageRow("technical")).getByRole("button", { name: "Editar" }),
    );
    const edited = await screen.findByRole("dialog", {
      name: "Editar tipo de etapa do relato",
    });
    expect(
      within(edited).getByText(
        "Pré-preenchida por Técnica, Programação em par · 63 relatos",
      ),
    ).toBeInTheDocument();
    expect(
      within(edited).getByRole("button", { name: "Remover o tópico 1" }),
    ).toBeInTheDocument();
  });

  it("says a remap and a move in Portuguese", async () => {
    const user = userEvent.setup();
    await renderInPortuguese(<Tab tab="types" />, { wrapper });
    await waitFor(() => expect(typeRow("take_home")).not.toBeNull());

    fireEvent.change(within(typeRow("take_home")).getByRole("combobox"), {
      target: { value: "technical" },
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Desafio para casa agora pré-preenche Técnica. Os relatos já compartilhados mantêm a etapa.",
    );

    within(typeRow("technical"))
      .getByRole("button", { name: "Mover Technical" })
      .focus();
    await user.keyboard("{ArrowDown}");
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent(
        "Técnica foi para a posição 4.",
      ),
    );
  });

  it("says a refused delete in Portuguese below md, once, in place", async () => {
    mockPhoneViewport();
    admin.deleteInterviewType.mockRejectedValue(refusal("ADM-1020"));
    const user = userEvent.setup();
    await renderInPortuguese(<Tab tab="types" />, { wrapper });

    await user.click(
      await screen.findByRole("button", {
        name: "Ações de Pair programming",
      }),
    );
    await user.click(
      within(
        await screen.findByRole("dialog", { name: "Programação em par" }),
      ).getByRole("button", { name: "Excluir" }),
    );
    const confirm = await screen.findByRole("alertdialog", {
      name: "Excluir Programação em par?",
    });
    await user.click(within(confirm).getByRole("button", { name: "Excluir" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Este tipo está em uso: arquive-o em vez de excluir",
    );
    expect(toast.error).not.toHaveBeenCalled();
  });

  it("writes the New type and New stage type sheets in Portuguese below md", async () => {
    mockPhoneViewport();
    const user = userEvent.setup();
    const { unmount } = await renderInPortuguese(<Tab tab="types" />, {
      wrapper,
    });

    await user.click(
      await screen.findByRole("button", { name: "+ Novo tipo" }),
    );
    const typeSheet = await screen.findByRole("dialog", {
      name: "Novo tipo de entrevista",
    });
    expect(within(typeSheet).getByLabelText(/Nome em inglês/)).toBeVisible();
    expect(
      within(typeSheet).getByRole("radio", { name: "Triagem" }),
    ).toBeInTheDocument();
    expect(
      within(typeSheet).getByRole("button", { name: "Criar" }),
    ).toBeInTheDocument();
    unmount();

    await renderInPortuguese(<Tab tab="stages" />, { wrapper });
    await user.click(
      await screen.findByRole("button", { name: "+ Novo tipo de etapa" }),
    );
    const stageSheet = await screen.findByRole("dialog", {
      name: "Novo tipo de etapa do relato",
    });
    expect(
      within(stageSheet).getByRole("button", { name: "+ Adicionar tópico" }),
    ).toBeInTheDocument();
    expect(
      within(stageSheet).getByText(
        "0 de 12. Mostrados nesta ordem como chips no relato; os usuários ainda podem digitar os seus.",
      ),
    ).toBeInTheDocument();
    expect(
      within(stageSheet).getByRole("button", { name: "Cancelar" }),
    ).toBeInTheDocument();
  });
});
