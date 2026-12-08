import { CircleDashed, Users } from "lucide-react";
import { describe, expect, it } from "vitest";

import { FINALIZE_OUTCOME_COPY } from "@/components/applications/application-close-copy";
import {
  CLOSE_TYPE_OPTIONS,
  EVENT_TYPE_CONFIG,
  EVENT_TYPE_OPTIONS,
  SALARY_PERIOD_LABELS,
  interviewTypeOptions,
  stageLabel,
  stageShortLabel,
} from "@/components/timeline/timeline-options";
import { loadMessages } from "@/i18n/load-messages";
import { setTranslatorLocale } from "@/i18n/translator";
import {
  interviewTypeName,
  setInterviewTypeCatalog,
} from "@/lib/interview-type-label";
import {
  SEED_INTERVIEW_TYPE_ROWS,
  interviewTypeRow,
} from "@/test/interview-types";
import { SelectOptions } from "@/options";

/**
 * G9 (the PRD 0008 reference image): the interview event type uses the `Users`
 * icon everywhere it is drawn from `EVENT_TYPE_CONFIG` — the timeline event
 * card's tile, the read-only `EventTypeBadge`, and the Add-event dialog's
 * `EventTypeSelector` chip, which all read `config.icon` from this single
 * source rather than importing their own icon.
 */
describe("EVENT_TYPE_CONFIG.interview (G9)", () => {
  it("uses the Users icon", () => {
    expect(EVENT_TYPE_CONFIG.interview.icon).toBe(Users);
  });
});

/**
 * R-027: the shared stage label uses a spaced hyphen, not the old "·",
 * everywhere it is read from — the agenda pill, the header agenda dropdown,
 * agenda alerts, dashboard chart tooltips and timeline event action names.
 */
describe("stageLabel (R-027)", () => {
  it('joins an interview stage with " - "', () => {
    expect(stageLabel("interview", "initial_screening")).toBe(
      "Interview - Initial screening",
    );
  });

  it("a non-interview stage has no separator to change", () => {
    expect(stageLabel("offer")).toBe("Offer");
    expect(stageLabel("denied")).toBe("Denied");
  });
});

/**
 * The close dialog's chips: None (the old outcome picker's muted look and
 * words, ported whole), then Offer and Denied with their event look and the
 * old picker's line explaining what closing with each does.
 */
describe("CLOSE_TYPE_OPTIONS", () => {
  it("is None, Offer, Denied, never Interview", () => {
    expect(CLOSE_TYPE_OPTIONS.map((option) => option.value)).toEqual([
      "none",
      "offer",
      "denied",
    ]);
  });

  it("None keeps the old outcome picker's look and words", () => {
    expect(CLOSE_TYPE_OPTIONS[0]).toEqual({
      value: "none",
      label: "None",
      icon: CircleDashed,
      hint: FINALIZE_OUTCOME_COPY.none.description,
      tileClass: "bg-muted text-muted-foreground ring-border",
      selectedClass: "border-muted-foreground/40 bg-accent text-foreground",
    });
  });

  it.each(["offer", "denied"] as const)(
    "%s keeps its event look, with the closing explanation as its hint",
    (type) => {
      const option = CLOSE_TYPE_OPTIONS.find((o) => o.value === type)!;
      const config = EVENT_TYPE_CONFIG[type];
      expect(option.label).toBe(config.label);
      expect(option.icon).toBe(config.icon);
      expect(option.tileClass).toBe(config.tileClass);
      expect(option.selectedClass).toBe(config.selectedClass);
      expect(option.hint).toBe(FINALIZE_OUTCOME_COPY[type].description);
    },
  );

  it("leaves Add event's options and hints untouched", () => {
    expect(EVENT_TYPE_OPTIONS.map((option) => option.value)).toEqual([
      "interview",
      "offer",
      "denied",
    ]);
    expect(EVENT_TYPE_CONFIG.offer.hint).toBe(
      "An offer was extended — record the salary.",
    );
  });
});

/**
 * The shared stage vocabulary follows the active language at the moment it
 * is read: Portuguese words, the same spaced hyphen; English is unchanged
 * (the setup resets the translator to `en` after each test).
 */
describe("stage vocabulary by language", () => {
  it("reads Portuguese under pt-BR, keeping the hyphen joiner", async () => {
    setTranslatorLocale("pt-BR", await loadMessages("pt-BR"));
    expect(stageLabel("interview", "technical")).toBe("Entrevista - Técnica");
    expect(stageLabel("interview", "initial_screening")).toBe(
      "Entrevista - Triagem inicial",
    );
    expect(stageLabel("offer")).toBe("Oferta");
    expect(stageLabel("denied")).toBe("Recusada");
    expect(stageShortLabel("interview", "hiring_manager")).toBe(
      "Gestor da vaga",
    );
    expect(interviewTypeName("take_home")).toBe("Desafio para casa");
    expect(SALARY_PERIOD_LABELS.monthly).toBe("Mensal");
    expect(SelectOptions.WORK_MODE.map((o) => o.label)).toEqual([
      "Remoto",
      "Híbrido",
      "Presencial",
    ]);
  });

  it("keeps the English words under en", () => {
    expect(stageLabel("interview", "technical")).toBe("Interview - Technical");
    expect(stageShortLabel("interview", "hiring_manager")).toBe(
      "Hiring manager",
    );
    expect(interviewTypeName("take_home")).toBe("Take-home");
    expect(SALARY_PERIOD_LABELS.monthly).toBe("Monthly");
    expect(SelectOptions.WORK_MODE.map((o) => o.label)).toEqual([
      "Remote",
      "Hybrid",
      "On-site",
    ]);
  });
});

/**
 * The picker's options for an edited event (ADR-0029): the key it holds
 * stays listed; it is marked archived only when its row says so.
 */
describe("interviewTypeOptions(current)", () => {
  it("marks the held key archived when its row is archived", () => {
    setInterviewTypeCatalog(
      SEED_INTERVIEW_TYPE_ROWS.map((row) =>
        row.key === "cultural" ? { ...row, archived: true } : row,
      ),
    );

    const held = interviewTypeOptions("cultural").find(
      (option) => option.value === "cultural",
    );

    expect(held?.archived).toBe(true);
  });

  it("keeps a held key with no row yet, unmarked, at the end", () => {
    setInterviewTypeCatalog(SEED_INTERVIEW_TYPE_ROWS);

    const options = interviewTypeOptions("pair_programming");

    expect(options.at(-1)).toMatchObject({
      value: "pair_programming",
      archived: false,
    });
    expect(options.filter((option) => option.archived)).toEqual([]);
  });

  it("lists an active held key once", () => {
    setInterviewTypeCatalog([
      ...SEED_INTERVIEW_TYPE_ROWS,
      interviewTypeRow({ key: "pair_programming" }),
    ]);

    const options = interviewTypeOptions("pair_programming");

    expect(
      options.filter((option) => option.value === "pair_programming"),
    ).toHaveLength(1);
  });
});
