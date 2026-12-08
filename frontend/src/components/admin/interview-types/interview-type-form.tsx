"use client";

import { useId, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";
import { useLocale, useTranslations } from "next-intl";
import { z } from "zod";

import { typeKeyOf } from "@/components/admin/interview-types/type-key";
import { cn } from "@/lib/utils";
import type {
  AdminInterviewType,
  AdminReportStageType,
  InterviewTypeCreate,
} from "@/services/types/admin";

const MAX_NAME = 40;

function schema(t: ReturnType<typeof useTranslations>) {
  const name = z
    .string()
    .trim()
    .min(1, t("typeEdit.errors.nameRequired"))
    .max(MAX_NAME, t("typeEdit.errors.nameTooLong"));
  return z.object({
    name_en: name.refine((value) => typeKeyOf(value) !== "", {
      message: t("typeEdit.errors.keyEmpty"),
    }),
    name_pt_br: name,
    report_stage_type: z.string().min(1, t("typeEdit.errors.stageRequired")),
  });
}

export interface InterviewTypeFormProps {
  /** The row being edited, or null for a new type. */
  row: AdminInterviewType | null;
  /** Every report stage type; the active ones are offered. */
  stages: readonly AdminReportStageType[];
  /** Below md: the board's sheet classes; else the desktop dialog's. */
  phone: boolean;
  /** Resolves with the refusal's words (said in place below md), or nothing. */
  onSave: (data: InterviewTypeCreate) => Promise<string | void>;
  onCancel: () => void;
  pending: boolean;
}

/**
 * The body of AdminTypeEdit / DeskAdminTypeEdit (ADR-0029, R-021): both
 * names (required, at most 40), the key (made from the English name on a
 * new type and shown read-only; fixed once created), the report stage it
 * pre-fills (the active stage types, no "None"), and the foot. `unknown`
 * always pre-fills Other: its stage is shown, not offered (R-023).
 */
export function InterviewTypeForm({
  row,
  stages,
  phone,
  onSave,
  onCancel,
  pending,
}: InterviewTypeFormProps) {
  const t = useTranslations("admin.interviewTypes");
  const locale = useLocale();
  const ids = useId();
  const [refusal, setRefusal] = useState<string | null>(null);
  const form = useForm<InterviewTypeCreate>({
    resolver: zodResolver(schema(t)),
    defaultValues: {
      name_en: row?.name_en ?? "",
      name_pt_br: row?.name_pt_br ?? "",
      report_stage_type: row?.report_stage_type ?? "",
    },
  });
  const nameEn = useWatch({ control: form.control, name: "name_en" });
  const picked = useWatch({ control: form.control, name: "report_stage_type" });
  const errors = form.formState.errors;
  const locked = row?.is_system ?? false;
  const offered = stages.filter(
    (stage) => !stage.archived || stage.key === row?.report_stage_type,
  );
  const key = row ? row.key : typeKeyOf(nameEn ?? "");

  const submit = form.handleSubmit(async (values) => {
    if (pending) return;
    setRefusal(null);
    const words = await onSave({
      name_en: values.name_en.trim(),
      name_pt_br: values.name_pt_br.trim(),
      report_stage_type: values.report_stage_type,
    });
    if (words && phone) setRefusal(words);
  });

  const label = phone
    ? "ph-it-lbl"
    : "mb-1.5 block text-[13px] font-semibold text-foreground";
  const input = phone
    ? "ph-it-input"
    : "h-12 w-full rounded-[14px] border border-border-strong bg-background px-3.5 text-base text-foreground";
  const hint = phone
    ? "ph-hint"
    : "text-[13px] leading-snug text-muted-foreground";
  const error = phone
    ? "ph-it-error"
    : "mt-1.5 text-[13px] text-[var(--destructive-text)]";
  const mark = (
    <span
      className={phone ? "ph-it-req" : "ml-0.5 text-[var(--destructive-text)]"}
      aria-hidden="true"
    >
      {t("required")}
    </span>
  );

  return (
    <form
      noValidate
      onSubmit={submit}
      data-slot="interview-type-form"
      className={phone ? "ph-it-form" : "flex min-h-0 flex-1 flex-col"}
    >
      <div
        className={
          phone
            ? "ph-it-scroll"
            : "flex min-h-0 flex-1 flex-col gap-[18px] overflow-y-auto pb-4"
        }
      >
        <p className={hint}>
          {row
            ? t("typeEdit.editHint", { events: row.events })
            : t("typeEdit.newHint")}
        </p>
        <div className={phone ? "ph-it-names" : "grid grid-cols-2 gap-3"}>
          <div>
            <label className={label} htmlFor={`${ids}-en`}>
              {t("typeEdit.nameEn")}
              {mark}
            </label>
            <input
              id={`${ids}-en`}
              className={input}
              maxLength={MAX_NAME}
              aria-required="true"
              aria-invalid={errors.name_en ? true : undefined}
              aria-describedby={errors.name_en ? `${ids}-en-e` : undefined}
              {...form.register("name_en")}
            />
            {errors.name_en ? (
              <p id={`${ids}-en-e`} className={error}>
                {errors.name_en.message}
              </p>
            ) : null}
          </div>
          <div>
            <label className={label} htmlFor={`${ids}-pt`}>
              {t("typeEdit.namePt")}
              {mark}
            </label>
            <input
              id={`${ids}-pt`}
              className={input}
              maxLength={MAX_NAME}
              aria-required="true"
              aria-invalid={errors.name_pt_br ? true : undefined}
              aria-describedby={errors.name_pt_br ? `${ids}-pt-e` : undefined}
              {...form.register("name_pt_br")}
            />
            {errors.name_pt_br ? (
              <p id={`${ids}-pt-e`} className={error}>
                {errors.name_pt_br.message}
              </p>
            ) : null}
          </div>
        </div>
        <div>
          <label className={label} htmlFor={`${ids}-key`}>
            {t("typeEdit.key")}
            {row ? null : mark}
          </label>
          <input
            id={`${ids}-key`}
            data-slot="type-key"
            className={cn(
              input,
              phone ? "ph-mono ph-it-key" : "font-numeric",
              row ? "bg-muted text-muted-foreground" : undefined,
            )}
            value={key}
            readOnly
            aria-describedby={`${ids}-key-h`}
          />
          <p
            id={`${ids}-key-h`}
            className={cn(hint, phone ? "ph-it-gap" : "mt-1.5")}
          >
            {row ? t("typeEdit.keyHintEdit") : t("typeEdit.keyHintNew")}
          </p>
        </div>
        <fieldset
          className={phone ? "ph-it-fs" : "m-0 min-w-0 border-0 p-0"}
          aria-describedby={`${ids}-stage-h`}
          aria-invalid={errors.report_stage_type ? true : undefined}
        >
          <legend className={cn(label, phone ? "ph-it-legend" : "mb-2")}>
            {t("typeEdit.stage")}
            {mark}
          </legend>
          <div className={phone ? "ph-it-radios" : "grid grid-cols-2 gap-2"}>
            {offered.map((stage) => {
              const on = picked === stage.key;
              return (
                <label
                  key={stage.key}
                  data-slot="stage-option"
                  data-on={on || undefined}
                  className={
                    phone
                      ? "ph-it-radio"
                      : cn(
                          "relative flex min-h-12 cursor-pointer items-center gap-2.5 rounded-xl border px-3",
                          on
                            ? "border-primary bg-primary-muted"
                            : "border-border bg-background",
                          locked && !on && "cursor-not-allowed opacity-50",
                        )
                  }
                >
                  <input
                    type="radio"
                    className={phone ? "ph-sr" : "sr-only"}
                    value={stage.key}
                    disabled={locked && !on}
                    {...form.register("report_stage_type")}
                  />
                  <span
                    aria-hidden="true"
                    className={
                      phone
                        ? "ph-it-dot"
                        : cn(
                            "size-[18px] shrink-0 rounded-full border-solid",
                            on
                              ? "border-[5px] border-primary"
                              : "border-2 border-border-strong",
                          )
                    }
                  />
                  <span className="text-sm font-medium">
                    {locale === "pt-BR" ? stage.name_pt_br : stage.name_en}
                  </span>
                </label>
              );
            })}
          </div>
          {errors.report_stage_type ? (
            <p className={error}>{errors.report_stage_type.message}</p>
          ) : null}
          <p
            id={`${ids}-stage-h`}
            className={cn(hint, phone ? "ph-it-gap" : "mt-1")}
          >
            {locked ? t("types.systemStage") : t("typeEdit.stageHint")}
          </p>
        </fieldset>
        {refusal ? (
          <p role="alert" data-slot="type-form-refusal" className="ph-it-error">
            {refusal}
          </p>
        ) : null}
      </div>
      <div
        className={
          phone
            ? "ph-it-foot"
            : "-mx-7 flex items-center gap-4 border-t border-border px-7 pt-4 pb-5"
        }
      >
        <p className={cn(hint, phone ? undefined : "flex-1")}>
          {t("typeEdit.foot")}
        </p>
        <div className={phone ? "ph-it-foot-row" : "ml-auto flex gap-2"}>
          <button
            type="button"
            onClick={onCancel}
            className={
              phone
                ? "ph-btn ph-sec ph-it-cancel"
                : "h-[52px] w-[120px] rounded-2xl bg-muted px-5 text-[15px] font-semibold text-foreground"
            }
          >
            {t("typeEdit.cancel")}
          </button>
          <button
            type="submit"
            aria-disabled={pending || undefined}
            data-action="save-interview-type"
            className={
              phone
                ? "ph-btn ph-pri ph-it-save"
                : "h-[52px] min-w-40 rounded-2xl bg-primary px-5 text-[15px] font-semibold text-primary-foreground"
            }
          >
            {pending
              ? t("typeEdit.saving")
              : row
                ? t("typeEdit.save")
                : t("typeEdit.create")}
          </button>
        </div>
      </div>
    </form>
  );
}
