"use client";

import { useTranslations } from "next-intl";
import { useState, type KeyboardEvent } from "react";
import { Check } from "lucide-react";

import { RequiredMark } from "@/components/stage-report/required-mark";
import {
  MAX_TOPICS,
  MAX_TOPIC_LENGTH,
} from "@/components/stage-report/report-form";
import { LABEL_CLASS, chipClass } from "@/components/stage-report/report-ui";

export interface TopicPickerProps {
  /** The chosen stage's suggestions, in the user's language. */
  suggestions: readonly string[];
  /** Topics the user typed. */
  extra: readonly string[];
  value: readonly string[];
  onChange: (topics: string[], extra: string[]) => void;
  disabled?: boolean;
}

const same = (a: string, b: string) =>
  a.localeCompare(b, undefined, { sensitivity: "accent" }) === 0;

/**
 * Topics (R-009): the stage's suggestions plus "+ Other topic" (Enter
 * adds and picks it). One to eight, 40 characters each; a ninth is not
 * picked.
 */
export function TopicPicker({
  suggestions,
  extra,
  value,
  onChange,
  disabled,
}: TopicPickerProps) {
  const t = useTranslations("stageReport");
  const [draft, setDraft] = useState("");
  const all = [
    ...suggestions,
    ...extra.filter((topic) => !suggestions.some((s) => same(s, topic))),
  ];

  const toggle = (label: string) => {
    const on = value.includes(label);
    if (on) {
      onChange(
        value.filter((topic) => topic !== label),
        [...extra],
      );
    } else if (value.length < MAX_TOPICS) {
      onChange([...value, label], [...extra]);
    }
  };

  const add = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const label = draft.trim().slice(0, MAX_TOPIC_LENGTH);
    if (!label) return;
    setDraft("");
    const known = all.find((topic) => same(topic, label));
    if (known) {
      if (!value.includes(known) && value.length < MAX_TOPICS) {
        onChange([...value, known], [...extra]);
      }
      return;
    }
    onChange(value.length < MAX_TOPICS ? [...value, label] : [...value], [
      ...extra,
      label,
    ]);
  };

  return (
    <div>
      <span className={LABEL_CLASS} id="report-topics">
        {t("topics")}
        <RequiredMark announce />
      </span>
      <div
        role="group"
        aria-labelledby="report-topics"
        className="flex flex-wrap gap-2"
      >
        {all.map((label) => {
          const on = value.includes(label);
          return (
            <button
              key={label}
              type="button"
              className={chipClass(on)}
              aria-pressed={on}
              disabled={disabled}
              onClick={() => toggle(label)}
            >
              {on ? <Check aria-hidden className="size-3.5" /> : null}
              {label}
            </button>
          );
        })}
        <input
          className={chipClass(false, "w-[132px] cursor-text")}
          aria-label={t("otherTopicLabel")}
          placeholder={t("otherTopic")}
          maxLength={MAX_TOPIC_LENGTH}
          value={draft}
          disabled={disabled}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={add}
        />
      </div>
    </div>
  );
}
