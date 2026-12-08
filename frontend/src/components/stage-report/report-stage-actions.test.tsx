import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ReportStageActions } from "@/components/stage-report/report-stage-actions";

describe("ReportStageActions — statuses on the application screen (R-013)", () => {
  it("Scheduled says it will ask on the next update, with no action", () => {
    render(<ReportStageActions status="not_yet" onReport={() => {}} />);
    expect(screen.getByText("Scheduled")).toBeInTheDocument();
    expect(
      screen.getByText("Not yet happened · we'll ask on your next update"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it.each([
    ["pending", "Report pending", "Add report"],
    ["skipped", "Skipped", "Report it after all"],
    ["reported", "Reported", "View or edit your report"],
  ] as const)(
    "%s shows its pill and opens the report",
    async (status, pill, action) => {
      const onReport = vi.fn();
      render(<ReportStageActions status={status} onReport={onReport} />);
      expect(screen.getByText(pill)).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: action }));
      expect(onReport).toHaveBeenCalledTimes(1);
    },
  );

  it("shows nothing for a stage never asked (no feature, or logged before it)", () => {
    const { container } = render(
      <ReportStageActions status={null} onReport={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("a stage logged before the feature can still be reported, with no pill", async () => {
    const onReport = vi.fn();
    render(<ReportStageActions status={null} canReport onReport={onReport} />);
    expect(
      screen.queryByText(/pending|skipped|reported|scheduled/i),
    ).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Add report" }));
    expect(onReport).toHaveBeenCalledTimes(1);
  });
});
