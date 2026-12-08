import { describe, expect, it, vi } from "vitest";

import ptBR from "@/i18n/messages/pt-BR.json";
import { setTranslatorLocale } from "@/i18n/translator";
import {
  activeInterviewTypes,
  getInterviewTypeCatalog,
  interviewTypeName,
  interviewTypeShortName,
  setInterviewTypeCatalog,
  subscribeInterviewTypeCatalog,
} from "@/lib/interview-type-label";
import {
  SEED_INTERVIEW_TYPE_ROWS,
  interviewTypeRow,
} from "@/test/interview-types";

/**
 * ADR-0029, R-025, R-026: interview type names come from the table, in the
 * user's language and the admins' order; the seeds keep their short chart
 * labels from the message files; a key with no row falls back to its seed
 * short label, else to the key.
 */

const PAIR = interviewTypeRow({
  key: "pair_programming",
  name_en: "Pair programming",
  name_pt_br: "Programação em par",
  sort_order: 2,
});

describe("interviewTypeName", () => {
  it("names a type from the table in the user's language", () => {
    setInterviewTypeCatalog([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);

    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
    expect(interviewTypeName("technical")).toBe("Technical");
    expect(interviewTypeName(null)).toBe("Unknown");

    setTranslatorLocale("pt-BR", ptBR);
    expect(interviewTypeName("pair_programming")).toBe("Programação em par");
    expect(interviewTypeName("hiring_manager")).toBe("Gestor da vaga");
    expect(interviewTypeName("technical", "en")).toBe("Technical");
  });

  it("follows an admin's rename at once", () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "final" ? { ...row, name_en: "Final round" } : row,
      ),
    );

    expect(interviewTypeName("final")).toBe("Final round");
  });

  it("falls back to the seed's short label, else the key", () => {
    setInterviewTypeCatalog([]);

    expect(interviewTypeName("initial_screening")).toBe("Screening");
    expect(interviewTypeName("pair_programming")).toBe("pair_programming");
  });

  it("names an archived type: it stays on the events that use it", () => {
    setInterviewTypeCatalog([{ ...PAIR, archived: true }]);

    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
  });
});

describe("interviewTypeShortName", () => {
  it("keeps the seeds' short labels and names any other type", () => {
    setInterviewTypeCatalog([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);

    expect(interviewTypeShortName("hiring_manager")).toBe("Manager");
    expect(interviewTypeShortName("pair_programming")).toBe("Pair programming");
    setTranslatorLocale("pt-BR", ptBR);
    expect(interviewTypeShortName("hiring_manager")).toBe("Gestor");
  });
});

describe("the catalog", () => {
  it("keeps the admins' order and offers the active rows only", () => {
    setInterviewTypeCatalog([
      { ...PAIR, sort_order: 0 },
      ...SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "cultural" ? { ...row, archived: true } : row,
      ),
    ]);

    expect(getInterviewTypeCatalog()[0].key).toBe("pair_programming");
    const active = activeInterviewTypes().map((row) => row.key);
    expect(active[0]).toBe("pair_programming");
    expect(active).not.toContain("cultural");
    expect(active).toHaveLength(7);
  });

  it("tells its subscribers when an answer lands", () => {
    const listener = vi.fn();
    const stop = subscribeInterviewTypeCatalog(listener);

    setInterviewTypeCatalog([PAIR]);
    stop();
    setInterviewTypeCatalog([]);

    expect(listener).toHaveBeenCalledTimes(1);
  });
});
