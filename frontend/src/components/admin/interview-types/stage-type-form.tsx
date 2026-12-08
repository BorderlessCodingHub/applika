"use client";

import { useId, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { X } from "lucide-react";
import { useFieldArray, useForm, useWatch } from "react-hook-form";
import { useTranslations } from "next-intl";
import { z } from "zod";

import { FormFootButtons } from "@/components/admin/interview-types/form-foot-buttons";
import { typeKeyOf } from "@/components/admin/interview-types/type-key";
import { cn } from "@/lib/utils";
import type {
  AdminReportStageType,
  ReportStageTypeCreate,
} from "@/services/types/admin";

const MAX_NAME = 40;
const MAX_LABEL = 40;
export const MAX_TOPICS = 12;

function schema(t: ReturnType<typeof useTranslations>) {
  const name = z
    .string()
    .trim()
    .min(1, t("typeEdit.errors.nameRequired"))
    .max(MAX_NAME, t("typeEdit.errors.nameTooLong"));
  const label = z
    .string()
    .trim()
    .min(1, t("stageEdit.errors.topicBoth"))
    .max(MAX_LABEL, t("stageEdit.errors.topicTooLong"));
  return z.object({
    name_en: name.refine((value) => typeKeyOf(value) !== "", {
      message: t("typeEdit.errors.keyEmpty"),
    }),
    name_pt_br: name,
    topics: z
      .array(z.object({ label_en: label, label_pt_br: label }))
      .max(MAX_TOPICS),
  });
}

export interface StageTypeFormProps {
  /** The row being edited, or null for a new stage type. */
  row: AdminReportStageType | null;
  /** "Pre-filled by …" words for the edited row (names, joined). */
  usedBy: string | null;
  phone: boolean;
  onSave: (data: ReportStageTypeCreate) => Promise<string | void>;
  onCancel: () => void;
  pending: boolean;
}

/**
 * The body of AdminStageEdit / DeskAdminStageEdit (ADR-0029, R-022): both
 * names, the key (read-only), and the suggested topics, each an English
 * and a Portuguese label (the board's "full form"), at most 12, in the order
 * the report shows them as chips. Saving replaces the topics as a whole.
 */
export function StageTypeForm({
  row,
  usedBy,
  phone,
  onSave,
  onCancel,
  pending,
}: StageTypeFormProps) {
  const t = useTranslations("admin.interviewTypes");
  const ids = useId();
  const [refusal, setRefusal] = useState<string | null>(null);
  const form = useForm<ReportStageTypeCreate>({
    resolver: zodResolver(schema(t)),
    defaultValues: {
      name_en: row?.name_en ?? "",
      name_pt_br: row?.name_pt_br ?? "",
      topics: row?.topics.map((topic) => ({ ...topic })) ?? [],
    },
  });
  const topics = useFieldArray({ control: form.control, name: "topics" });
  const nameEn = useWatch({ control: form.control, name: "name_en" });
  const errors = form.formState.errors;
  const key = row ? row.key : typeKeyOf(nameEn ?? "");
  const full = topics.fields.length >= MAX_TOPICS;

  const submit = form.handleSubmit(async (values) => {
    if (pending) return;
    setRefusal(null);
    const words = await onSave({
      name_en: values.name_en.trim(),
      name_pt_br: values.name_pt_br.trim(),
      topics: values.topics.map((topic) => ({
        label_en: topic.label_en.trim(),
        label_pt_br: topic.label_pt_br.trim(),
      })),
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
      data-slot="stage-type-form"
      className={phone ? "ph-it-form" : "flex min-h-0 flex-1 flex-col"}
    >
      <div
        className={
          phone
            ? "ph-it-scroll"
            : "flex min-h-0 flex-1 flex-col gap-[18px] overflow-y-auto pb-4"
        }
      >
        <p className={hint} data-slot="stage-form-lead">
          {row
            ? (usedBy ?? t("stages.notUsed", { reports: row.reports }))
            : t("stageEdit.newHint")}
        </p>
        {row?.is_system ? (
          <p className={hint}>{t("stageEdit.otherHint")}</p>
        ) : null}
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
          </label>
          <input
            id={`${ids}-key`}
            data-slot="stage-key"
            className={cn(
              input,
              phone ? "ph-mono ph-it-key" : "font-numeric",
              "bg-muted text-muted-foreground",
            )}
            value={key}
            readOnly
            aria-describedby={`${ids}-key-h`}
          />
          <p
            id={`${ids}-key-h`}
            className={cn(hint, phone ? "ph-it-gap" : "mt-1.5")}
          >
            {row ? t("stageEdit.keyHintEdit") : t("stageEdit.keyHintNew")}
          </p>
        </div>
        <div role="group" aria-labelledby={`${ids}-tp`}>
          <span id={`${ids}-tp`} className={label}>
            {t("stageEdit.topics")}
          </span>
          <ol
            data-slot="stage-topics"
            className={
              phone ? "ph-it-topics" : "m-0 flex list-none flex-col gap-2 p-0"
            }
          >
            {topics.fields.map((field, index) => {
              const n = index + 1;
              const topicErrors = errors.topics?.[index];
              // One message per label, said once when both say the same.
              const enError = topicErrors?.label_en?.message;
              const ptError = topicErrors?.label_pt_br?.message;
              const ptOwn = ptError !== undefined && ptError !== enError;
              const enErrorId = `${ids}-topic-${index}-en-e`;
              const ptErrorId = ptOwn
                ? `${ids}-topic-${index}-pt-e`
                : enErrorId;
              return (
                <li
                  key={field.id}
                  data-slot="stage-topic"
                  className={
                    phone
                      ? "ph-it-topic"
                      : "grid grid-cols-[1fr_1fr_44px] items-start gap-2"
                  }
                >
                  <input
                    className={input}
                    maxLength={MAX_LABEL}
                    aria-label={t("stageEdit.topicEn", { n })}
                    placeholder={t("stageEdit.topicEnPlaceholder")}
                    aria-invalid={enError !== undefined || undefined}
                    aria-describedby={
                      enError !== undefined ? enErrorId : undefined
                    }
                    {...form.register(`topics.${index}.label_en`)}
                  />
                  <input
                    className={input}
                    maxLength={MAX_LABEL}
                    lang="pt-BR"
                    aria-label={t("stageEdit.topicPt", { n })}
                    placeholder={t("stageEdit.topicPtPlaceholder")}
                    aria-invalid={ptError !== undefined || undefined}
                    aria-describedby={
                      ptError !== undefined ? ptErrorId : undefined
                    }
                    {...form.register(`topics.${index}.label_pt_br`)}
                  />
                  <button
                    type="button"
                    aria-label={t("stageEdit.removeTopic", { n })}
                    onClick={() => topics.remove(index)}
                    className={
                      phone
                        ? "ph-it-topic-x"
                        : "flex size-11 items-center justify-center rounded-full text-muted-foreground hover:bg-muted"
                    }
                  >
                    <X size={16} strokeWidth={2.5} aria-hidden="true" />
                  </button>
                  {enError !== undefined ? (
                    <p id={enErrorId} className={cn(error, "col-span-3")}>
                      {enError}
                    </p>
                  ) : null}
                  {ptOwn ? (
                    <p id={ptErrorId} className={cn(error, "col-span-3")}>
                      {ptError}
                    </p>
                  ) : null}
                </li>
              );
            })}
          </ol>
          <button
            type="button"
            data-action="add-topic"
            aria-disabled={full || undefined}
            onClick={() => {
              if (full) return;
              topics.append({ label_en: "", label_pt_br: "" });
            }}
            className={
              phone
                ? "ph-chip ph-it-add"
                : cn(
                    "mt-2 inline-flex h-9 items-center rounded-full border border-border-strong bg-background px-3 text-sm font-medium",
                    full && "cursor-not-allowed opacity-40",
                  )
            }
          >
            {t("stageEdit.addTopic")}
          </button>
          <p
            data-slot="stage-topics-count"
            className={cn(hint, phone ? "ph-it-gap" : "mt-1.5")}
          >
            {t("stageEdit.topicsCount", { count: topics.fields.length })}
          </p>
        </div>
        {refusal ? (
          <p
            role="alert"
            data-slot="stage-form-refusal"
            className="ph-it-error"
          >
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
          {t("stageEdit.foot")}
        </p>
        <FormFootButtons
          phone={phone}
          pending={pending}
          action="save-stage-type"
          onCancel={onCancel}
          cancel={t("typeEdit.cancel")}
          save={
            pending
              ? t("typeEdit.saving")
              : row
                ? t("typeEdit.save")
                : t("typeEdit.create")
          }
        />
      </div>
    </form>
  );
}
