"use client";

import { useTranslations } from "next-intl";

import { RequiredMark } from "@/components/stage-report/required-mark";
import { DIFFICULTY_LEVELS } from "@/components/stage-report/report-form";
import {
  LABEL_CLASS,
  SEG_CLASS,
  segItemClass,
} from "@/components/stage-report/report-ui";

export interface DifficultyScaleProps {
  /** 0: none chosen. */
  value: number;
  onChange: (value: number) => void;
  /** "Difficulty" (a stage) or "Whole process, difficulty" (an outcome). */
  label: string;
  disabled?: boolean;
}

/** 1 (very easy) to 5 (very hard), the chosen level named in the middle. */
export function DifficultyScale({
  value,
  onChange,
  label,
  disabled,
}: DifficultyScaleProps) {
  const t = useTranslations("stageReport");
  const id = "report-difficulty";
  return (
    <div>
      <span className={LABEL_CLASS} id={id}>
        {label}
        <RequiredMark announce />
      </span>
      <div
        role="group"
        aria-labelledby={id}
        className={`${SEG_CLASS} grid-cols-5`}
      >
        {DIFFICULTY_LEVELS.map((level) => (
          <button
            key={level}
            type="button"
            className={segItemClass(value === level)}
            aria-pressed={value === level}
            aria-label={t("difficultyOption", {
              level,
              label: t(`difficultyLevel.${level}`),
            })}
            disabled={disabled}
            onClick={() => onChange(level)}
          >
            <span className="font-numeric">{level}</span>
          </button>
        ))}
      </div>
      <p className="mt-1.5 flex justify-between text-[13px] text-muted-foreground">
        <span>{t("difficultyLevel.1")}</span>
        <span className="font-semibold text-foreground">
          {value ? t(`difficultyLevel.${value}`) : null}
        </span>
        <span>{t("difficultyLevel.5")}</span>
      </p>
    </div>
  );
}
