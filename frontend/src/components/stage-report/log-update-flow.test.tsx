import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LogUpdateFlow } from "@/components/stage-report/log-update-flow";
import { services } from "@/services/services";
import type { TimelineEvent } from "@/services/types/timeline";
import { SEED_INTERVIEW_TYPE_ROWS } from "@/test/interview-types";

vi.mock("@/services/services", () => ({
  services: {
    features: { getMine: vi.fn() },
    timeline: {
      list: vi.fn(),
      create: vi.fn(),
      update: vi.fn(),
      listInterviewTypes: vi.fn(),
      listReportStageTypes: vi.fn(),
      putStageReport: vi.fn(),
    },
    applications: { finalize: vi.fn() },
  },
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

function event(overrides: Partial<TimelineEvent>): TimelineEvent {
  return {
    id: "e1",
    application_id: "app-1",
    user_id: "1",
    event_type: "interview",
    interview_type: "technical",
    denied_reason: null,
    event_date: "2026-10-30",
    observation: null,
    salary_period: null,
    salary_amount: null,
    salary_currency: null,
    created_at: "2026-10-30T10:00:00Z",
    updated_at: null,
    occurred: false,
    report_status: "not_yet",
    report: null,
    ...overrides,
  };
}

function withFeature(on: boolean) {
  vi.mocked(services.features.getMine).mockResolvedValue(
    on ? [{ key: "interview_reports", stage: "beta" }] : [],
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(services.timeline.listInterviewTypes).mockResolvedValue([
    ...SEED_INTERVIEW_TYPE_ROWS,
  ]);
  vi.mocked(services.timeline.listReportStageTypes).mockResolvedValue([
    {
      key: "technical",
      name_en: "Technical",
      name_pt_br: "Técnica",
      is_system: false,
      topics: [],
    },
    {
      key: "other",
      name_en: "Other",
      name_pt_br: "Outra",
      is_system: true,
      topics: [],
    },
  ]);
  vi.mocked(services.timeline.putStageReport).mockResolvedValue({
    public_id: "p".repeat(22),
    kind: "interview",
    skipped: true,
    stage_type: null,
    stage_name: null,
    topics: [],
    difficulty: null,
    notes: null,
    how: null,
    feedback: null,
    negotiation: null,
  });
});

function flow(purpose: "event" | "close" = "event") {
  const onOpenChange = vi.fn();
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
  }
  render(
    <LogUpdateFlow
      applicationId="app-1"
      purpose={purpose}
      open
      onOpenChange={onOpenChange}
      event={null}
      otherEvents={[]}
      companyName="Northwind Labs"
    />,
    { wrapper: Wrapper },
  );
  return onOpenChange;
}

const happened = () =>
  screen.queryByRole("group", { name: /^Has it happened\?/ });

describe("LogUpdateFlow — without the reports feature", () => {
  it("is the event form as it always was: no question, no report", async () => {
    withFeature(false);
    vi.mocked(services.timeline.list).mockResolvedValue([event({})]);
    flow();
    expect(
      await screen.findByRole("dialog", { name: "Add event" }),
    ).toBeInTheDocument();
    // The features have answered: the form shows only once they have.
    expect(services.features.getMine).toHaveBeenCalled();
    expect(happened()).toBeNull();
    expect(screen.queryByText(/How was the/)).toBeNull();
  });

  it("shows nothing while the features load, so no plain form gives way to the flow", async () => {
    vi.mocked(services.features.getMine).mockReturnValue(new Promise(() => {}));
    vi.mocked(services.timeline.list).mockResolvedValue([]);
    flow();
    await waitFor(() => expect(services.features.getMine).toHaveBeenCalled());
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("LogUpdateFlow — with the reports feature (R-001..R-005)", () => {
  it("asks the last stage's report first; dismissing it cancels the update", async () => {
    withFeature(true);
    vi.mocked(services.timeline.list).mockResolvedValue([event({})]);
    const user = userEvent.setup();
    const onOpenChange = flow();
    expect(
      await screen.findByRole("dialog", {
        name: "How was the technical interview?",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Step 1 of 3 · Before your update"),
    ).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(services.timeline.create).not.toHaveBeenCalled();
    // Dismissed, not skipped: the stage stays due (R-008).
    expect(services.timeline.putStageReport).not.toHaveBeenCalled();
  });

  it("an offer or a denial never asks Has it happened? (R-004)", async () => {
    withFeature(true);
    vi.mocked(services.timeline.list).mockResolvedValue([]);
    const user = userEvent.setup();
    flow();
    const form = await screen.findByRole("dialog", { name: "Add event" });
    expect(happened()).toBeInTheDocument();
    for (const type of ["Offer", "Denied"]) {
      await user.click(within(form).getByRole("radio", { name: type }));
      expect(happened()).toBeNull();
      expect(
        within(form).getByText(
          "Offers and denials have always happened, so their report comes right after this step.",
        ),
      ).toBeInTheDocument();
    }
    await user.click(within(form).getByRole("radio", { name: "Interview" }));
    expect(happened()).toBeInTheDocument();
  });

  it("skip, then the event: Has it happened? is required, Yes asks for its report", async () => {
    withFeature(true);
    vi.mocked(services.timeline.list).mockResolvedValue([event({})]);
    vi.mocked(services.timeline.create).mockResolvedValue(
      event({
        id: "e2",
        interview_type: "unknown",
        event_date: "2026-11-06",
        occurred: true,
        report_status: "pending",
      }),
    );
    const user = userEvent.setup();
    const onOpenChange = flow();
    await screen.findByRole("dialog", {
      name: "How was the technical interview?",
    });
    await user.click(
      screen.getByRole("checkbox", { name: /skip this report/i }),
    );
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "e1",
        { skipped: true },
      ),
    );

    expect(
      await screen.findByText("Step 2 of 3 · New update"),
    ).toBeInTheDocument();
    expect(screen.getByText("Pick one to save.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /add event/i }));
    expect(
      await screen.findByText("Tell us if it has happened."),
    ).toBeInTheDocument();
    expect(services.timeline.create).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Yes, it's done" }));
    expect(
      screen.getByText("Next: a short report on it, shared without your name."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /add event/i }));
    await waitFor(() =>
      expect(services.timeline.create).toHaveBeenCalledWith(
        "app-1",
        expect.objectContaining({ event_type: "interview", occurred: true }),
      ),
    );
    expect(
      await screen.findByText("Step 3 of 3 · This update"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("dialog", { name: "How was the interview?" }),
    ).toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it("Not yet saves with no report and ends the flow", async () => {
    withFeature(true);
    vi.mocked(services.timeline.list).mockResolvedValue([]);
    vi.mocked(services.timeline.create).mockResolvedValue(event({ id: "e2" }));
    const user = userEvent.setup();
    const onOpenChange = flow();
    // The features answer first (the shell has them cached in the app).
    expect(
      await screen.findByText("First update · nothing to report yet"),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Not yet" }));
    await user.click(screen.getByRole("button", { name: /add event/i }));
    await waitFor(() =>
      expect(services.timeline.create).toHaveBeenCalledWith(
        "app-1",
        expect.objectContaining({ occurred: false }),
      ),
    );
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(screen.queryByText(/How was the/)).toBeNull();
  });

  it("closing asks the due stage before the close form (R-005)", async () => {
    withFeature(true);
    vi.mocked(services.timeline.list).mockResolvedValue([
      event({ report_status: "pending", occurred: true }),
    ]);
    const user = userEvent.setup();
    flow("close");
    expect(
      await screen.findByText("Step 1 of 2 · Before you close"),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("checkbox", { name: /skip this report/i }),
    );
    await user.click(screen.getByRole("button", { name: "Continue" }));
    const close = await screen.findByRole("dialog", {
      name: "Close application",
    });
    expect(close).toHaveTextContent("Step 2 of 2 · Close");
    expect(close).toHaveTextContent(
      "Offer or Denied adds that event and asks for its own report next, as in Log update.",
    );
  });

  it("a close with Denied reads the timeline again and asks the outcome's own report (R-004)", async () => {
    withFeature(true);
    const reported = event({ report_status: "reported", occurred: true });
    vi.mocked(services.timeline.list)
      .mockResolvedValueOnce([reported])
      .mockResolvedValue([
        reported,
        event({
          id: "d1",
          event_type: "denied",
          interview_type: null,
          denied_reason: "unknown",
          event_date: "2026-11-06",
          occurred: true,
          report_status: "pending",
        }),
      ]);
    vi.mocked(services.applications.finalize).mockResolvedValue({
      id: "app-1",
    } as never);
    const user = userEvent.setup();
    const onOpenChange = flow("close");
    const close = await screen.findByRole("dialog", {
      name: "Close application",
    });
    await user.click(within(close).getByRole("radio", { name: "Denied" }));
    await user.click(
      within(close).getByRole("button", { name: "Close application" }),
    );
    await waitFor(() =>
      expect(services.applications.finalize).toHaveBeenCalledWith(
        "app-1",
        expect.objectContaining({ outcome: "denied" }),
      ),
    );
    expect(
      await screen.findByRole("dialog", { name: "How did the process end?" }),
    ).toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
    await user.click(
      screen.getByRole("checkbox", { name: /skip this report/i }),
    );
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() =>
      expect(services.timeline.putStageReport).toHaveBeenCalledWith(
        "app-1",
        "d1",
        { skipped: true },
      ),
    );
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });
});
