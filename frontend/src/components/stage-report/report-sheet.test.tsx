import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  ReportSheet,
  type ReportSheetProps,
} from "@/components/stage-report/report-sheet";
import type { TimelineEventView } from "@/components/timeline/timeline-types";
import { setInterviewTypeCatalog } from "@/lib/interview-type-label";
import { services } from "@/services/services";
import type { OwnReport, ReportStageTypeRow } from "@/services/types/timeline";
import { SEED_INTERVIEW_TYPE_ROWS } from "@/test/interview-types";
import { mockPhoneViewport } from "@/test/phone";
import { renderInPortuguese } from "@/test/portuguese";

vi.mock("@/services/services", () => ({
  services: {
    timeline: {
      list: vi.fn(),
      listInterviewTypes: vi.fn(),
      listReportStageTypes: vi.fn(),
      putStageReport: vi.fn(),
    },
  },
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const STAGES: ReportStageTypeRow[] = [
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
    topics: [
      { label_en: "System design", label_pt_br: "Design de sistemas" },
      { label_en: "SQL", label_pt_br: "SQL" },
    ],
  },
  {
    key: "other",
    name_en: "Other",
    name_pt_br: "Outra",
    is_system: true,
    topics: [],
  },
];

const INTERVIEW: TimelineEventView = {
  id: "e1",
  type: "interview",
  interviewType: "technical",
  eventDate: "2026-10-30",
  reportStatus: "pending",
};

beforeEach(() => {
  vi.mocked(services.timeline.listReportStageTypes).mockResolvedValue(STAGES);
  vi.mocked(services.timeline.putStageReport).mockReset();
  vi.mocked(services.timeline.putStageReport).mockImplementation(
    async (_app, _event, payload) => ({
      public_id: "p".repeat(22),
      kind: "interview",
      skipped: "skipped" in payload,
      stage_type: null,
      stage_name: null,
      topics: [],
      difficulty: null,
      notes: null,
      how: null,
      feedback: null,
      negotiation: null,
    }),
  );
});

afterEach(() => vi.clearAllMocks());

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function sheet(props: Partial<ReportSheetProps> = {}) {
  const onOpenChange = vi.fn();
  const onAnswered = vi.fn();
  const view = render(
    <ReportSheet
      open
      onOpenChange={onOpenChange}
      applicationId="app-1"
      event={INTERVIEW}
      context="beforeUpdate"
      step={{ index: 1, total: 3 }}
      companyName="Northwind Labs"
      onAnswered={onAnswered}
      {...props}
    />,
    { wrapper },
  );
  return { ...view, onOpenChange, onAnswered };
}

const share = () => screen.getByRole("button", { name: /share report/i });

/** The element that names `control`: its `aria-labelledby`, or its `<label>`. */
function labelOf(control: HTMLElement): HTMLElement {
  const id = control.getAttribute("aria-labelledby");
  const label = id
    ? document.getElementById(id)
    : document.querySelector<HTMLElement>(`label[for="${control.id}"]`);
  expect(label, control.outerHTML).not.toBeNull();
  return label!;
}

/** Every marked field: its label carries the board's `*` (R-006). */
function expectMarked(controls: HTMLElement[]) {
  for (const control of controls) {
    expect(
      labelOf(control).querySelector('[data-slot="required-mark"]'),
      labelOf(control).textContent ?? "",
    ).not.toBeNull();
  }
}

const notesBox = () => screen.getByRole("textbox", { name: /next candidate/i });

const OWN: OwnReport = {
  public_id: "p",
  kind: "interview",
  skipped: false,
  stage_type: "technical",
  stage_type_name_en: "Technical",
  stage_type_name_pt_br: "Técnica",
  stage_name: null,
  topics: ["SQL"],
  difficulty: 5,
  notes: "Hard one.",
  how: null,
  feedback: null,
  negotiation: null,
};

describe("ReportSheet — looks required (R-006, R-007)", () => {
  it("asks about the stage with the board's words, and has no close button", async () => {
    sheet();
    expect(
      await screen.findByRole("dialog", {
        name: "How was the technical interview?",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Step 1 of 3 · Before your update"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Northwind Labs · .* · shared without your name/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /close/i })).toBeNull();
    // The stage is pre-filled from the interview type, and says so.
    expect(
      await screen.findByRole("button", { name: "Technical", pressed: true }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Pre-filled from Technical interview"),
    ).toBeInTheDocument();
    // Every field carries the mark; the notes are required.
    expect(
      screen.getByRole("textbox", {
        name: /what should the next candidate know/i,
      }),
    ).toHaveAttribute("aria-required", "true");
    expectMarked([
      screen.getByRole("group", { name: /^Stage/ }),
      screen.getByRole("group", { name: /^Topics/ }),
      screen.getByRole("group", { name: /^Difficulty/ }),
      notesBox(),
    ]);
    // A group of buttons says it is required to a screen reader too.
    expect(
      screen.getByRole("group", { name: "Topics (required)" }),
    ).toBeInTheDocument();
  });

  it("has one Skip box, right after the notes (R-007)", async () => {
    sheet();
    await screen.findByRole("button", { name: "SQL" });
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(1);
    const controls = [
      ...screen
        .getByRole("dialog")
        .querySelectorAll<HTMLElement>("button, input, textarea, select"),
    ];
    const notes = controls.indexOf(notesBox());
    expect(notes).toBeGreaterThan(-1);
    expect(controls[notes + 1]).toBe(boxes[0]);
    expect(
      notesBox().compareDocumentPosition(boxes[0]) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("keeps Share off, naming what is missing, until every marked field is filled", async () => {
    const user = userEvent.setup();
    const { onAnswered } = sheet();
    await screen.findByRole("button", { name: "SQL" });
    expect(share()).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Add a topic, the difficulty, a note — or tick Skip.",
    );
    await user.click(share());
    expect(services.timeline.putStageReport).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "SQL" }));
    await user.click(screen.getByRole("button", { name: "4, Hard" }));
    expect(screen.getByRole("status")).toHaveTextContent(
      "Add a note — or tick Skip.",
    );
    await user.type(
      screen.getByRole("textbox", { name: /next candidate/i }),
      "Trade-offs.",
    );
    expect(screen.queryByRole("status")).toBeNull();
    expect(share()).toHaveAttribute("aria-disabled", "false");
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        {
          stage_type: "technical",
          topics: ["SQL"],
          difficulty: 4,
          notes: "Trade-offs.",
        },
      ),
    );
    expect(onAnswered).toHaveBeenCalled();
  });

  it("Skip dims the fields, turns the button into Continue and sends only the skip", async () => {
    const user = userEvent.setup();
    sheet();
    await screen.findByRole("button", { name: "SQL" });
    const skip = screen.getByRole("checkbox", { name: /skip this report/i });
    const fields = () =>
      screen.getByRole("group", { name: /^Topics/ }).closest("fieldset");
    await user.click(skip);
    expect(screen.getByRole("button", { name: "Continue" })).toHaveAttribute(
      "aria-disabled",
      "false",
    );
    expect(fields()).toBeDisabled();
    expect(fields()).toHaveClass("opacity-35");
    // Unticked: the fields come back and the button shares again.
    await user.click(skip);
    expect(fields()).toBeEnabled();
    expect(fields()).not.toHaveClass("opacity-35");
    expect(share()).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    await user.click(skip);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        { skipped: true },
      ),
    );
  });

  it("Other asks for a Stage name, and Unknown pre-fills Other", async () => {
    const user = userEvent.setup();
    sheet({ event: { ...INTERVIEW, interviewType: "unknown" } });
    expect(
      await screen.findByRole("dialog", { name: "How was the interview?" }),
    ).toBeInTheDocument();
    const name = await screen.findByRole("textbox", { name: /stage name/i });
    expect(name).toHaveAttribute("maxLength", "40");
    // The user may pick another stage instead: the name goes away.
    await user.click(screen.getByRole("button", { name: "Screening" }));
    expect(screen.queryByRole("textbox", { name: /stage name/i })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Other" }));
    await user.click(screen.getByRole("checkbox", { name: /skip/i }));
    await user.click(screen.getByRole("checkbox", { name: /skip/i }));
    await user.type(
      screen.getByRole("textbox", { name: /other topic/i }),
      "Group exercise{Enter}",
    );
    await user.click(screen.getByRole("button", { name: "3, Medium" }));
    await user.type(
      screen.getByRole("textbox", { name: /next candidate/i }),
      "x",
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Other needs the stage name — add it or tick Skip.",
    );
    expect(
      screen.getByRole("button", { name: /group exercise/i, pressed: true }),
    ).toBeInTheDocument();
  });

  it("Esc answers nothing: the sheet asks to close and nothing is sent (R-008)", async () => {
    const user = userEvent.setup();
    const { onOpenChange } = sheet();
    await screen.findByRole("button", { name: "SQL" });
    await user.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(services.timeline.putStageReport).not.toHaveBeenCalled();
  });

  it("a tap on the phone's scrim answers nothing either (R-008)", async () => {
    mockPhoneViewport();
    const { onOpenChange } = sheet();
    await screen.findByRole("button", { name: "SQL" });
    await new Promise((resolve) => setTimeout(resolve, 0));
    fireEvent.pointerDown(document.body);
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(services.timeline.putStageReport).not.toHaveBeenCalled();
  });
});

describe("ReportSheet — an interview report's fields (R-009)", () => {
  it("topics: one to eight, 40 characters each; a ninth stays unpicked", async () => {
    const user = userEvent.setup();
    sheet();
    await screen.findByRole("button", { name: "SQL" });
    const other = screen.getByRole("textbox", { name: /other topic/i });
    expect(other).toHaveAttribute("maxLength", "40");
    await user.type(other, `${"x".repeat(41)}{Enter}`);
    expect(
      screen.getByRole("button", { name: "x".repeat(40), pressed: true }),
    ).toBeInTheDocument();
    for (const n of [1, 2, 3, 4, 5, 6, 7]) {
      await user.type(other, `Topic ${n}{Enter}`);
    }
    const picked = () =>
      within(screen.getByRole("group", { name: /^Topics/ })).getAllByRole(
        "button",
        { pressed: true },
      );
    expect(picked()).toHaveLength(8);
    // A ninth, typed or suggested, is offered but not picked.
    await user.type(other, "Topic 9{Enter}");
    const ninth = screen.getByRole("button", { name: "Topic 9" });
    expect(ninth).toHaveAttribute("aria-pressed", "false");
    await user.click(screen.getByRole("button", { name: "SQL" }));
    expect(
      screen.getByRole("button", { name: "SQL", pressed: false }),
    ).toBeInTheDocument();
    expect(picked()).toHaveLength(8);
  });

  it("difficulty runs from 1, Very easy to 5, Very hard; notes take 1000 characters", async () => {
    sheet();
    await screen.findByRole("button", { name: "SQL" });
    const scale = within(screen.getByRole("group", { name: /^Difficulty/ }));
    expect(
      scale.getAllByRole("button").map((b) => b.getAttribute("aria-label")),
    ).toEqual([
      "1, Very easy",
      "2, Easy",
      "3, Medium",
      "4, Hard",
      "5, Very hard",
    ]);
    expect(screen.getByText("Very easy")).toBeInTheDocument();
    expect(screen.getByText("Very hard")).toBeInTheDocument();
    expect(notesBox()).toHaveAttribute("maxLength", "1000");
  });

  it("follows the pre-fill while the interview types load, until a stage is picked", async () => {
    setInterviewTypeCatalog([]);
    sheet();
    expect(
      await screen.findByRole("button", { name: "Other", pressed: true }),
    ).toBeInTheDocument();
    act(() => setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS));
    expect(
      await screen.findByRole("button", { name: "Technical", pressed: true }),
    ).toBeInTheDocument();
  });

  it("a stage picked before the interview types land stays picked", async () => {
    const user = userEvent.setup();
    setInterviewTypeCatalog([]);
    sheet();
    await user.click(await screen.findByRole("button", { name: "Screening" }));
    act(() => setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS));
    expect(
      screen.getByRole("button", { name: "Screening", pressed: true }),
    ).toBeInTheDocument();
  });

  it("a Stage name typed under the Other pre-fill keeps Other once the interview types land", async () => {
    const user = userEvent.setup();
    setInterviewTypeCatalog([]);
    sheet();
    await screen.findByRole("button", { name: "Other", pressed: true });
    await user.type(
      screen.getByRole("textbox", { name: /stage name/i }),
      "Panel",
    );
    act(() => setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS));
    expect(
      screen.getByRole("button", { name: "Other", pressed: true }),
    ).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /stage name/i })).toHaveValue(
      "Panel",
    );
    await user.type(
      screen.getByRole("textbox", { name: /other topic/i }),
      "Group exercise{Enter}",
    );
    await user.click(screen.getByRole("button", { name: "3, Medium" }));
    await user.type(notesBox(), "Bring questions.");
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        {
          stage_type: "other",
          stage_name: "Panel",
          topics: ["Group exercise"],
          difficulty: 3,
          notes: "Bring questions.",
        },
      ),
    );
  });

  it("a topic picked keeps its stage when the interview type is remapped meanwhile", async () => {
    const user = userEvent.setup();
    sheet();
    await user.click(await screen.findByRole("button", { name: "SQL" }));
    act(() =>
      setInterviewTypeCatalog(
        SEED_INTERVIEW_TYPE_ROWS.map((row) =>
          row.key === "technical"
            ? { ...row, report_stage_type: "screening" }
            : row,
        ),
      ),
    );
    expect(
      screen.getByRole("button", { name: "Technical", pressed: true }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "SQL", pressed: true }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "4, Hard" }));
    await user.type(notesBox(), "Joins.");
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        {
          stage_type: "technical",
          topics: ["SQL"],
          difficulty: 4,
          notes: "Joins.",
        },
      ),
    );
  });

  it("a type remapped to another stage pre-fills the new one (edge case 23)", async () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "technical"
          ? { ...row, report_stage_type: "screening" }
          : row,
      ),
    );
    sheet();
    expect(
      await screen.findByRole("button", { name: "Screening", pressed: true }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Pre-filled from Technical interview"),
    ).toBeInTheDocument();
  });
});

describe("ReportSheet — offer and denied (R-010, R-011)", () => {
  it("a denial asks how they told you and whether they gave feedback", async () => {
    const user = userEvent.setup();
    sheet({
      event: {
        id: "d1",
        type: "denied",
        eventDate: "2026-11-06",
        reportStatus: "pending",
      },
      context: "thisUpdate",
      step: { index: 3, total: 3 },
    });
    expect(
      screen.getByText("Step 3 of 3 · About the outcome"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("dialog", { name: "How did the process end?" }),
    ).toBeInTheDocument();
    for (const how of [
      "Email",
      "Call",
      "Platform message",
      "In the interview",
      "No answer",
    ]) {
      expect(screen.getByRole("button", { name: how })).toBeInTheDocument();
    }
    expectMarked([
      screen.getByRole("group", { name: /^How did they tell you/ }),
      screen.getByRole("group", { name: /^Did they give feedback/ }),
      screen.getByRole("group", { name: /^Whole process, difficulty/ }),
      notesBox(),
    ]);
    // R-006: the hint names what is missing.
    expect(screen.getByRole("status")).toHaveTextContent(
      "Add how they told you, whether they gave feedback, the difficulty, a note — or tick Skip.",
    );
    await user.click(screen.getByRole("button", { name: "Email" }));
    expect(screen.getByRole("status")).toHaveTextContent(
      "Add whether they gave feedback, the difficulty, a note — or tick Skip.",
    );
    // R-010: specific, generic or none, one at a time.
    const feedback = within(
      screen.getByRole("group", { name: /^Did they give feedback/ }),
    );
    for (const option of ["Specific", "Generic", "None"]) {
      await user.click(feedback.getByRole("button", { name: option }));
      expect(
        feedback
          .getAllByRole("button", { pressed: true })
          .map((b) => b.textContent),
      ).toEqual([option]);
    }
    await user.click(feedback.getByRole("button", { name: "Generic" }));
    await user.click(screen.getByRole("button", { name: "2, Easy" }));
    await user.type(
      screen.getByRole("textbox", { name: /next candidate/i }),
      "Form email.",
    );
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "d1",
        {
          how: "email",
          feedback: "generic",
          difficulty: 2,
          notes: "Form email.",
        },
      ),
    );
  });

  it("an offer asks how it came and the room to negotiate, never a salary", async () => {
    const user = userEvent.setup();
    sheet({
      event: {
        id: "o1",
        type: "offer",
        eventDate: "2026-11-20",
        reportStatus: "pending",
      },
      context: "thisUpdate",
    });
    expect(screen.getByText(/salary never is/)).toBeInTheDocument();
    expectMarked([
      screen.getByRole("group", { name: /^How did the offer come/ }),
      screen.getByRole("group", { name: /^Room to negotiate/ }),
      screen.getByRole("group", { name: /^Whole process, difficulty/ }),
      notesBox(),
    ]);
    expect(screen.getByRole("status")).toHaveTextContent(
      "Add how the offer came, the room to negotiate, the difficulty, a note — or tick Skip.",
    );
    // R-011: no salary, amount or currency field; the notes are the only text.
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getAllByRole("textbox")).toEqual([notesBox()]);
    expect(within(dialog).queryByRole("spinbutton")).toBeNull();
    expect(within(dialog).queryByRole("combobox")).toBeNull();
    expect(
      within(dialog).queryByLabelText(/salary|amount|currency/i),
    ).toBeNull();
    await user.click(screen.getByRole("button", { name: "Meeting" }));
    await user.click(screen.getByRole("button", { name: "Didn’t try" }));
    await user.click(screen.getByRole("button", { name: "3, Medium" }));
    await user.type(notesBox(), "Three weeks.");
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "o1",
        {
          how: "meeting",
          negotiation: "didnt_try",
          difficulty: 3,
          notes: "Three weeks.",
        },
      ),
    );
    for (const word of [
      "Call",
      "Email",
      "Meeting",
      "Platform message",
      "Yes",
      "Some",
      "No",
      "Didn’t try",
    ]) {
      expect(screen.getByRole("button", { name: word })).toBeInTheDocument();
    }
    expect(
      screen.getByText(
        "I'd rather not share how it ended. The offer is already saved.",
      ),
    ).toBeInTheDocument();
  });
});

describe("ReportSheet — phone, later, Portuguese (R-013, R-037)", () => {
  it("is a bottom sheet below md, with the same body", async () => {
    mockPhoneViewport();
    sheet({ context: "beforeClose", step: { index: 1, total: 2 } });
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveAttribute("data-slot", "phone-sheet");
    // No close button on a phone either (R-006).
    expect(within(dialog).queryByRole("button", { name: /close/i })).toBeNull();
    expect(
      within(dialog).getByText("Step 1 of 2 · Before you close"),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/still without a report/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "I'd rather not share this stage, or it never happened.",
      ),
    ).toBeInTheDocument();
  });

  it("re-opens the user's own report to change it", async () => {
    const user = userEvent.setup();
    sheet({
      context: "later",
      step: undefined,
      event: { ...INTERVIEW, reportStatus: "reported", report: OWN },
    });
    expect(screen.getByText("Your report")).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: "SQL", pressed: true }),
    ).toBeInTheDocument();
    expect(notesBox()).toHaveValue("Hard one.");
    expect(share()).toHaveAttribute("aria-disabled", "false");
    // One answer changed: the PUT carries the whole report, that one new.
    await user.click(screen.getByRole("button", { name: "3, Medium" }));
    await user.click(share());
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        {
          stage_type: "technical",
          topics: ["SQL"],
          difficulty: 3,
          notes: "Hard one.",
        },
      ),
    );
  });

  it("a report filed under an archived stage keeps showing it, by its name (edge case 24)", async () => {
    sheet({
      context: "later",
      step: undefined,
      event: {
        ...INTERVIEW,
        reportStatus: "reported",
        report: {
          ...OWN,
          stage_type: "cultural",
          stage_type_name_en: "Culture fit",
          stage_type_name_pt_br: "Fit cultural",
        },
      },
    });
    expect(
      await screen.findByRole("button", { name: "Culture fit", pressed: true }),
    ).toBeInTheDocument();
    const chips = within(
      screen.getByRole("group", { name: /^Stage/ }),
    ).getAllByRole("button");
    // Just before Other, which stays last.
    expect(chips.map((chip) => chip.textContent)).toEqual([
      "Screening",
      "Technical",
      "Culture fit",
      "Other",
    ]);
  });

  // The API lists the active stages only (an archived one is absent:
  // test_stage_types_are_the_active_rows_other_last_with_topics); the web
  // adds a stage only for the report that holds it.
  it("a new report offers exactly the stages the API lists, Other last", async () => {
    sheet();
    await screen.findByRole("button", { name: "Technical", pressed: true });
    expect(screen.queryByRole("button", { name: "Culture fit" })).toBeNull();
    expect(
      within(screen.getByRole("group", { name: /^Stage/ }))
        .getAllByRole("button")
        .map((chip) => chip.textContent),
    ).toEqual(["Screening", "Technical", "Other"]);
  });

  it("speaks Brazilian Portuguese", async () => {
    await renderInPortuguese(
      <ReportSheet
        open
        onOpenChange={() => {}}
        applicationId="app-1"
        event={INTERVIEW}
        context="beforeUpdate"
        step={{ index: 1, total: 3 }}
      />,
      { wrapper },
    );
    expect(
      await screen.findByRole("button", { name: "Técnica", pressed: true }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /pular este relato/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Compartilhar relato" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Etapa 1 de 3 · Antes da sua atualização"),
    ).toBeInTheDocument();
  });
});
