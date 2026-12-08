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
 * user's language and the admins' order, chart labels included, so a rename
 * reaches every surface; a key with no row falls back to its seed's name in
 * the message files (full, or short on a chart), else to the key.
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

  it("falls back to the seed's full name, else the key", () => {
    setInterviewTypeCatalog([]);

    expect(interviewTypeName("initial_screening")).toBe("Initial screening");
    expect(interviewTypeName("take_home")).toBe("Take-home");
    expect(interviewTypeName("pair_programming")).toBe("pair_programming");
    setTranslatorLocale("pt-BR", ptBR);
    expect(interviewTypeName("hiring_manager")).toBe("Gestor da vaga");
    expect(interviewTypeName("take_home")).toBe("Desafio para casa");
  });

  it("names an archived type: it stays on the events that use it", () => {
    setInterviewTypeCatalog([{ ...PAIR, archived: true }]);

    expect(interviewTypeName("pair_programming")).toBe("Pair programming");
  });
});

describe("interviewTypeShortName", () => {
  it("names every type from its row, seeds included", () => {
    setInterviewTypeCatalog([...SEED_INTERVIEW_TYPE_ROWS, PAIR]);

    expect(interviewTypeShortName("hiring_manager")).toBe("Hiring manager");
    expect(interviewTypeShortName("pair_programming")).toBe("Pair programming");
    setTranslatorLocale("pt-BR", ptBR);
    expect(interviewTypeShortName("hiring_manager")).toBe("Gestor da vaga");
  });

  it("follows an admin's rename of a seed (the chart axis)", () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "initial_screening"
          ? { ...row, name_en: "Recruiter call", name_pt_br: "Conversa com RH" }
          : row,
      ),
    );

    expect(interviewTypeShortName("initial_screening")).toBe("Recruiter call");
    setTranslatorLocale("pt-BR", ptBR);
    expect(interviewTypeShortName("initial_screening")).toBe("Conversa com RH");
  });

  it("keeps a seed's short label from the message files until the first answer lands", () => {
    setInterviewTypeCatalog([]);

    expect(interviewTypeShortName("initial_screening")).toBe("Screening");
    expect(interviewTypeShortName("hiring_manager")).toBe("Manager");
    expect(interviewTypeShortName("pair_programming")).toBe("pair_programming");
  });
});

describe("the catalog", () => {
  it("keeps the admins' order and offers the active rows only", () => {
    // The answer's own order is not trusted: sort_order 0 sent last still
    // comes first.
    setInterviewTypeCatalog([
      ...SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "cultural" ? { ...row, archived: true } : row,
      ),
      { ...PAIR, sort_order: 0 },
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
