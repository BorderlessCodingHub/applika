import { describe, expect, it } from "vitest";

import { withoutReport } from "@/hooks/use-company-reports";
import type {
  CompanyReportsPage,
  PublishedReport,
} from "@/services/interfaces/i-company-service";

function report(id: string): PublishedReport {
  return {
    public_id: id,
    kind: "interview",
    stage_type: "technical",
    stage_type_name_en: "Technical",
    stage_type_name_pt_br: "Técnica",
    stage_name: null,
    topics: [],
    difficulty: 3,
    notes: id,
    how: null,
    feedback: null,
    negotiation: null,
    month: "2026-11",
  };
}

function pages(...lists: string[][]) {
  const total = lists.flat().length + 1;
  return {
    pageParams: lists.map((_, index) => index * 4),
    pages: lists.map(
      (ids): CompanyReportsPage => ({
        enough_reports: true,
        items: ids.map(report),
        total,
      }),
    ),
  };
}

describe("a flagged report leaves the cached lists (R-018)", () => {
  it("drops it and lowers the total in every page of a list that held it", () => {
    const next = withoutReport(pages(["a", "b"], ["c"]), "c");
    expect(
      next?.pages.map((page) => page.items.map((i) => i.public_id)),
    ).toEqual([["a", "b"], []]);
    expect(
      next?.pages.map((page) => (page.enough_reports ? page.total : null)),
    ).toEqual([3, 3]);
  });

  it("keeps the count of a list that never showed it (another stage's)", () => {
    const outcomes = pages(["d", "e"]);
    expect(withoutReport(outcomes, "c")).toBe(outcomes);
  });

  it("leaves a list below the floor and an empty cache alone", () => {
    const below = {
      pageParams: [0],
      pages: [{ enough_reports: false, items: [] } as CompanyReportsPage],
    };
    expect(withoutReport(below, "c")).toBe(below);
    expect(withoutReport(undefined, "c")).toBeUndefined();
  });
});
