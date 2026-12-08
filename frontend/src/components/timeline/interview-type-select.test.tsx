import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { InterviewTypeSelect } from "@/components/timeline/interview-type-select";
import { interviewTypeOptions } from "@/components/timeline/timeline-options";
import { setInterviewTypeCatalog } from "@/lib/interview-type-label";
import {
  SEED_INTERVIEW_TYPE_ROWS,
  interviewTypeRow,
} from "@/test/interview-types";
import { renderInPortuguese } from "@/test/portuguese";

/**
 * R-026 and the edge case "An interview type is archived": the picker offers
 * the active managed types in the admins' order, named in the user's
 * language; an archived one leaves it, except on the event that holds it,
 * where it stays (marked) so the edit keeps it. A change to the catalog
 * reaches an open picker at once.
 */

const PAIR = interviewTypeRow({
  key: "pair_programming",
  name_en: "Pair programming",
  name_pt_br: "Programação em par",
  sort_order: 0,
});

/** The seeds (Cultural archived), then `rows`: the answer's own order. */
function catalogWith(...rows: ReturnType<typeof interviewTypeRow>[]) {
  setInterviewTypeCatalog([
    ...SEED_INTERVIEW_TYPE_ROWS.map((row) =>
      row.key === "cultural" ? { ...row, archived: true } : row,
    ),
    ...rows,
  ]);
}

async function openOptions(value = "unknown", current?: string | null) {
  const user = userEvent.setup();
  render(
    <InterviewTypeSelect
      value={value}
      current={current}
      onValueChange={vi.fn()}
    />,
  );
  await user.click(screen.getByRole("combobox"));
  return screen
    .getAllByRole("option")
    .map((option) => option.textContent ?? "");
}

describe("InterviewTypeSelect", () => {
  it("offers the active types in the admins' order, never an archived one", async () => {
    // PAIR (sort_order 0) comes last in the answer and first in the picker.
    catalogWith(PAIR);

    const options = await openOptions();

    expect(options[0]).toBe("Pair programming");
    expect(options).toEqual([
      "Pair programming",
      "Unknown",
      "Initial screening",
      "Technical",
      "Hiring manager",
      "Take-home",
      "Final",
    ]);
  });

  it("keeps the archived type an edited event holds, marked", async () => {
    catalogWith(PAIR);

    const options = await openOptions("cultural", "cultural");

    expect(options).toContain("Cultural· Archived");
    expect(options.indexOf("Cultural· Archived")).toBe(
      options.indexOf("Technical") + 1,
    );
  });

  it("keeps the held archived type offered after the user picks another", async () => {
    catalogWith(PAIR);

    // The form now holds Technical; the event was saved as Cultural.
    const options = await openOptions("technical", "cultural");

    expect(options).toContain("Cultural· Archived");
  });

  it("offers no archived type on a new event", async () => {
    catalogWith(PAIR);

    const options = await openOptions("unknown", null);

    expect(options.some((label) => label.startsWith("Cultural"))).toBe(false);
  });

  it("hands back the chosen key", async () => {
    catalogWith(PAIR);
    const onValueChange = vi.fn();
    const user = userEvent.setup();
    render(
      <InterviewTypeSelect value="unknown" onValueChange={onValueChange} />,
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "Pair programming" }));

    expect(onValueChange).toHaveBeenCalledWith("pair_programming");
  });

  it("names the types in Portuguese", async () => {
    catalogWith(PAIR);
    const user = userEvent.setup();
    await renderInPortuguese(
      <InterviewTypeSelect value="pair_programming" onValueChange={vi.fn()} />,
    );

    const trigger = screen.getByRole("combobox");
    expect(within(trigger).getByText("Programação em par")).toBeInTheDocument();
    await user.click(trigger);
    expect(
      screen.getByRole("option", { name: "Gestor da vaga" }),
    ).toBeInTheDocument();
  });

  it("shows an admin's new type as soon as the catalog has it", async () => {
    setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS);
    const user = userEvent.setup();
    render(<InterviewTypeSelect value="unknown" onValueChange={vi.fn()} />);

    act(() => catalogWith(PAIR));
    await user.click(screen.getByRole("combobox"));

    expect(
      screen.getByRole("option", { name: "Pair programming" }),
    ).toBeInTheDocument();
    expect(interviewTypeOptions()[0].value).toBe("pair_programming");
  });
});
