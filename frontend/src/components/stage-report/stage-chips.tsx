"use client";

import { useTranslations } from "next-intl";

import { RequiredMark } from "@/components/stage-report/required-mark";
import {
  MAX_STAGE_NAME,
  OTHER_STAGE,
} from "@/components/stage-report/report-form";
import {
  INPUT_CLASS,
  LABEL_CLASS,
  chipClass,
} from "@/components/stage-report/report-ui";
import { cn } from "@/lib/utils";
import type { ReportStageTypeRow } from "@/services/types/timeline";

export interface StageChipsProps {
  /** The active stage types, Other last (`GET /report-stage-types`). */
  stages: readonly ReportStageTypeRow[];
  value: string;
  onChange: (key: string) => void;
  /** The stage the event's interview type pre-fills. */
  prefill: string;
  /** That interview type's name, for "Pre-filled from … interview". */
  prefillTypeName: string;
  stageName: string;
  onStageNameChange: (name: string) => void;
  /** A stage type's name in the user's language. */
  nameOf: (stage: ReportStageTypeRow) => string;
  disabled?: boolean;
}

/**
 * The report's Stage (R-009, boards Main, ReportOther, OtherPick,
 * OtherNamed): one chip per active stage type, Other last, pre-filled from
 * the interview type and saying so; changing it says what it was. Other
 * always asks for a Stage name (D7), highlighted while it is empty. One row
 * that scrolls sideways on a phone; wrapped on a desktop.
 */
export function StageChips({
  stages,
  value,
  onChange,
  prefill,
  prefillTypeName,
  stageName,
  onStageNameChange,
  nameOf,
  disabled,
}: StageChipsProps) {
  const t = useTranslations("stageReport");
  const prefilled = stages.find((stage) => stage.key === prefill);
  const isOther = value === OTHER_STAGE;
  return (
    <div>
      <span
        className={cn(LABEL_CLASS, "flex justify-between gap-2")}
        id="report-stage"
      >
        <span>
          {t("stage")}
          <RequiredMark announce />
        </span>
        <span className="text-right font-medium text-muted-foreground">
          {value === prefill
            ? t("stagePrefilled", { type: prefillTypeName })
            : t("stageChanged", {
                stage: prefilled ? nameOf(prefilled) : prefill,
              })}
        </span>
      </span>
      <div
        role="group"
        aria-labelledby="report-stage"
        className="flex flex-wrap gap-2 max-md:-mx-5 max-md:[scrollbar-width:none] max-md:flex-nowrap max-md:overflow-x-auto max-md:px-5"
      >
        {stages.map((stage) => (
          <button
            key={stage.key}
            type="button"
            className={chipClass(value === stage.key)}
            aria-pressed={value === stage.key}
            disabled={disabled}
            onClick={() => onChange(stage.key)}
          >
            {nameOf(stage)}
          </button>
        ))}
      </div>
      {isOther ? (
        <div className="mt-2.5">
          <label className={LABEL_CLASS} htmlFor="report-stage-name">
            {t("stageName")}
            <RequiredMark />
          </label>
          <input
            id="report-stage-name"
            className={cn(
              INPUT_CLASS,
              "h-12",
              !stageName.trim() &&
                "border-primary ring-[3px] ring-primary-muted",
            )}
            aria-required="true"
            maxLength={MAX_STAGE_NAME}
            placeholder={t("stageNamePlaceholder")}
            value={stageName}
            disabled={disabled}
            onChange={(event) =>
              onStageNameChange(event.target.value.slice(0, MAX_STAGE_NAME))
            }
          />
        </div>
      ) : null}
    </div>
  );
}
