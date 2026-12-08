import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TimelinePanel } from "@/components/timeline/timeline-panel";

/**
 * The event form offers only interview, offer and denied: the empty timeline
 * invites the user to log those three and never notes or feedback.
 */
describe("TimelinePanel — empty state description", () => {
  it("names only the three event types the form offers", () => {
    render(<TimelinePanel events={[]} />);

    expect(screen.getByText("No events yet")).toBeInTheDocument();
    const description = screen.getByText(
      "Log interviews, offers, and rejections to build the story of this application.",
    );
    expect(description).toBeInTheDocument();
    expect(description.textContent).not.toMatch(/note|feedback/i);
  });
});

/**
 * ADR-0029 (R-013): each stage's report status rides on its card, and stays
 * on a closed or archived application, where editing is gone.
 */
describe("TimelinePanel — report statuses", () => {
  const events = [
    {
      id: "e1",
      type: "interview" as const,
      interviewType: "technical",
      eventDate: "2026-10-30",
      reportStatus: "pending" as const,
    },
  ];

  it("renders each card's report slot, read-only too", () => {
    render(
      <TimelinePanel
        events={events}
        readOnly
        renderActions={() => <button type="button">Edit</button>}
        renderReport={(event) => <span>{`report of ${event.id}`}</span>}
      />,
    );
    expect(screen.getByText("report of e1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
  });
});
