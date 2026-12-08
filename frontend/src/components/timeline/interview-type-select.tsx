"use client";

import { useTranslations } from "next-intl";

import { useId } from "react";

import { TIMELINE_COPY } from "@/components/timeline/timeline-copy";
import { interviewTypeOptions } from "@/components/timeline/timeline-options";
import { type InterviewType } from "@/components/timeline/timeline-types";
import { useInterviewTypeCatalog } from "@/hooks/use-interview-types";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

interface InterviewTypeSelectProps {
  /** Currently selected interview type. New interviews start at `unknown`. */
  value: InterviewType;
  /**
   * The type the edited event holds as saved (not the live form value): it
   * stays offered, marked when archived, while the user picks another, so
   * they can go back to it. Absent or null for a new event.
   */
  current?: InterviewType | null;
  /** Fired with the newly selected type. */
  onValueChange: (value: InterviewType) => void;
  /**
   * Types the user may not pick, e.g. `initial_screening` when the application
   * already has one — minus the event being edited. Disabled, not hidden.
   */
  disabledValues?: readonly InterviewType[];
  /** Disable the whole control (e.g. while saving). */
  disabled?: boolean;
  /** Trigger id; `<FormControl>` passes the one its `<FormLabel>` points at. */
  id?: string;
  "aria-invalid"?: boolean;
  "aria-labelledby"?: string;
  /** Hint/error ids; `<FormControl>` passes these through. */
  "aria-describedby"?: string;
  className?: string;
}

/**
 * Select for the managed interview types (ADR-0029, R-026): the active ones,
 * in the admins' order, named in the user's language. An archived type is
 * not offered, except the one the edited event holds as saved (`current`),
 * which stays listed (marked archived) so the edit keeps it, even after the
 * user picks another type and comes back. Render it only for
 * `interview` events. An option in `disabledValues` stays listed, is
 * announced as unavailable, and — for `initial_screening` — a hint under the
 * trigger says why. Controlled; re-renders when the catalog changes.
 */
export function InterviewTypeSelect({
  value,
  current = null,
  onValueChange,
  disabledValues = [],
  disabled,
  id,
  className,
  "aria-invalid": ariaInvalid,
  "aria-labelledby": ariaLabelledby,
  "aria-describedby": ariaDescribedby,
}: InterviewTypeSelectProps) {
  const t = useTranslations("timeline.form");
  useTranslations("timeline.copy");
  useInterviewTypeCatalog();
  const options = interviewTypeOptions(current);
  const hintId = useId();
  const screeningTaken = disabledValues.includes("initial_screening");
  const describedBy =
    [ariaDescribedby, screeningTaken ? hintId : null]
      .filter(Boolean)
      .join(" ") || undefined;

  return (
    // `relative`: Radix renders a hidden native <select> at position: absolute.
    <div className={cn("relative flex flex-col gap-1.5", className)}>
      <Select
        value={value}
        onValueChange={(next) => onValueChange(next as InterviewType)}
        disabled={disabled}
      >
        <SelectTrigger
          id={id}
          className="w-full"
          aria-invalid={ariaInvalid}
          aria-labelledby={ariaLabelledby}
          aria-describedby={describedBy}
          aria-label={ariaLabelledby ? undefined : t("interviewType")}
        >
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {options.map((option) => {
              const taken = disabledValues.includes(option.value);
              return (
                <SelectItem
                  key={option.value}
                  value={option.value}
                  disabled={taken}
                  data-archived={option.archived || undefined}
                >
                  {option.label}
                  {taken ? (
                    <span className="text-xs text-muted-foreground">
                      · {TIMELINE_COPY.interviewTypeTaken}
                    </span>
                  ) : option.archived ? (
                    <span className="text-xs text-muted-foreground">
                      · {TIMELINE_COPY.interviewTypeArchived}
                    </span>
                  ) : null}
                </SelectItem>
              );
            })}
          </SelectGroup>
        </SelectContent>
      </Select>
      {screeningTaken ? (
        <p id={hintId} className="text-xs text-muted-foreground">
          {TIMELINE_COPY.initialScreeningTaken}
        </p>
      ) : null}
    </div>
  );
}
