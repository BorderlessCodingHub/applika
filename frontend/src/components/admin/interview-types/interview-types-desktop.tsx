"use client";

import { useState, type DragEvent, type KeyboardEvent } from "react";
import Link from "next/link";
import { GripVertical } from "lucide-react";
import { useTranslations } from "next-intl";

import { InterviewTypeForm } from "@/components/admin/interview-types/interview-type-form";
import { StageTypeForm } from "@/components/admin/interview-types/stage-type-form";
import {
  stageAction,
  stageStatus,
  topicsPreview,
  typeAction,
  typeStatus,
  usedByWords,
  type RowStatus,
} from "@/components/admin/interview-types/interview-types-view";
import type { InterviewTypesAdmin } from "@/components/admin/interview-types/use-interview-types-admin";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type {
  AdminInterviewType,
  AdminReportStageType,
} from "@/services/types/admin";

export type InterviewTypesTab = "types" | "stages";

export const INTERVIEW_TYPES_PATHS: Record<InterviewTypesTab, string> = {
  types: "/admin/interview-types",
  stages: "/admin/interview-types/stages",
};

const PILL: Record<RowStatus, string> = {
  system: "bg-muted text-foreground",
  archived: "bg-muted text-muted-foreground",
  new: "bg-primary-muted text-accent-foreground",
  active: "bg-primary-muted text-accent-foreground",
};

const SELECT =
  "h-10 w-full rounded-[14px] border border-border-strong bg-background px-2.5 text-sm text-foreground disabled:cursor-not-allowed disabled:opacity-60";
const TH =
  "px-3 py-3.5 text-left text-xs font-semibold tracking-[0.06em] text-muted-foreground uppercase";
const LINK_BTN =
  "border-0 bg-transparent p-0 font-semibold text-muted-foreground hover:text-foreground";

/**
 * DeskAdminTypes / DeskAdminStages (ADR-0029, R-021, R-022), under today's
 * `AdminNav` at md and up: the section heading, lead and New button, the two
 * sub-tabs (links), what the last action did, the table, and the board's
 * hint. Rows reorder by drag or by the grip with Arrow Up / Down. The edit
 * dialogs and the delete confirmation sit on top.
 */
export function InterviewTypesDesktop({
  admin,
  tab,
}: {
  admin: InterviewTypesAdmin;
  tab: InterviewTypesTab;
}) {
  const t = useTranslations("admin.interviewTypes");
  const typesTab = tab === "types";

  return (
    <div data-slot="interview-types-desktop" className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-[1_1_420px]">
          <h1 className="font-display text-[22px] font-bold tracking-tight-display text-foreground">
            {typesTab ? t("tabs.types") : t("tabs.stagesLong")}
          </h1>
          <p className="mt-1 text-sm text-pretty text-muted-foreground">
            {typesTab ? t("types.leadDesktop") : t("stages.lead")}
          </p>
        </div>
        <Button
          data-action={typesTab ? "new-interview-type" : "new-stage-type"}
          className="h-11 rounded-2xl px-[18px] text-[15px] font-semibold"
          onClick={() =>
            admin.setSheet({ kind: typesTab ? "type" : "stage", row: null })
          }
        >
          {typesTab ? t("types.newDesktop") : t("stages.new")}
        </Button>
      </div>

      <SubTabs tab={tab} long />

      {admin.notice ? (
        <p
          role={admin.notice.tone}
          data-slot="interview-types-notice"
          className="m-0 rounded-[14px] bg-primary-muted px-4 py-3 text-sm"
        >
          {admin.notice.text}
        </p>
      ) : null}

      {typesTab ? <TypesTable admin={admin} /> : <StagesTable admin={admin} />}

      <p className="m-0 max-w-prose text-[13px] leading-snug text-muted-foreground">
        {typesTab ? t("types.hintDesktop") : t("stages.hintDesktop")}
      </p>

      <DesktopSheets admin={admin} />
    </div>
  );
}

/**
 * The board's "Interview setup" switch: two addresses, so a `nav` of two
 * links, the current one `aria-current="page"` (as the admin chips).
 */
export function SubTabs({
  tab,
  long = false,
  phone = false,
}: {
  tab: InterviewTypesTab;
  long?: boolean;
  phone?: boolean;
}) {
  const t = useTranslations("admin.interviewTypes");
  const items: [InterviewTypesTab, string][] = [
    ["types", t("tabs.types")],
    ["stages", long ? t("tabs.stagesLong") : t("tabs.stages")],
  ];
  return (
    <nav
      aria-label={t("tabsLabel")}
      data-slot="interview-setup-tabs"
      className={
        phone
          ? "ph-seg ph-it-seg"
          : "grid max-w-[420px] grid-cols-2 gap-1 rounded-[14px] bg-muted p-1"
      }
    >
      {items.map(([value, label]) => {
        const on = value === tab;
        return (
          <Link
            key={value}
            aria-current={on ? "page" : undefined}
            href={INTERVIEW_TYPES_PATHS[value]}
            className={
              phone
                ? cn(on && "ph-on")
                : cn(
                    "flex h-10 items-center justify-center rounded-[10px] text-sm font-medium text-muted-foreground",
                    on &&
                      "bg-surface font-semibold text-foreground shadow-card",
                  )
            }
          >
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

function Loading() {
  const t = useTranslations("admin.interviewTypes");
  return (
    <div
      role="status"
      aria-label={t("load.loading")}
      className="flex flex-col gap-2"
    >
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
      <Skeleton className="h-14 w-full" />
    </div>
  );
}

function Failed({ onRetry }: { onRetry: () => void }) {
  const t = useTranslations("admin.interviewTypes");
  return (
    <div role="alert" className="rounded-2xl bg-surface p-5 shadow-card">
      <p className="m-0 font-semibold">{t("load.errorTitle")}</p>
      <p className="mt-1 text-sm text-muted-foreground">
        {t("load.errorBody")}
      </p>
      <Button variant="secondary" className="mt-3" onClick={onRetry}>
        {t("load.retry")}
      </Button>
    </div>
  );
}

/** Drag a row over another to move it there; drop to save the order. */
function useRowDrag(onMove: (from: number, to: number) => void) {
  const [from, setFrom] = useState<number | null>(null);
  return {
    rowProps: (index: number, movable: boolean) =>
      movable
        ? {
            draggable: true,
            onDragStart: (event: DragEvent) => {
              event.dataTransfer.effectAllowed = "move";
              setFrom(index);
            },
            onDragOver: (event: DragEvent) => {
              if (from !== null) event.preventDefault();
            },
            onDrop: (event: DragEvent) => {
              event.preventDefault();
              if (from !== null && from !== index) onMove(from, index);
              setFrom(null);
            },
            onDragEnd: () => setFrom(null),
            "data-dragging": from === index || undefined,
          }
        : {},
  };
}

function gripKeys(onMove: (delta: number) => void) {
  return (event: KeyboardEvent) => {
    if (event.key === "ArrowUp") {
      event.preventDefault();
      onMove(-1);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      onMove(1);
    }
  };
}

function Grip({
  label,
  onMove,
  disabled,
}: {
  label: string;
  onMove: (delta: number) => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-disabled={disabled || undefined}
      onKeyDown={disabled ? undefined : gripKeys(onMove)}
      className={cn(
        "flex h-9 w-7 items-center justify-center border-0 bg-transparent text-muted-foreground",
        disabled ? "cursor-default opacity-40" : "cursor-grab",
      )}
    >
      <GripVertical size={16} aria-hidden="true" />
    </button>
  );
}

function TypesTable({ admin }: { admin: InterviewTypesAdmin }) {
  const t = useTranslations("admin.interviewTypes");
  const drag = useRowDrag((from, to) => admin.moveType(from, to - from));
  const { types, stages } = admin;

  if (types.isError || stages.isError) {
    return (
      <Failed
        onRetry={() => {
          void types.refetch();
          void stages.refetch();
        }}
      />
    );
  }
  if (!types.data || !stages.data) return <Loading />;
  const activeStages = stages.data.filter((stage) => !stage.archived);

  return (
    <div className="overflow-x-auto rounded-[20px] bg-surface shadow-card">
      <table
        data-slot="interview-types-table"
        className="w-full min-w-[900px] border-collapse text-sm"
      >
        <thead>
          <tr>
            <th scope="col" className={cn(TH, "w-7 pl-5")}>
              <span className="sr-only">{t("columns.order")}</span>
            </th>
            <th scope="col" className={TH}>
              {t("columns.type")}
            </th>
            <th scope="col" className={TH}>
              {t("columns.pt")}
            </th>
            <th scope="col" className={cn(TH, "w-[220px]")}>
              {t("columns.preFills")}
            </th>
            <th scope="col" className={cn(TH, "text-right")}>
              {t("columns.events")}
            </th>
            <th scope="col" className={TH}>
              {t("columns.status")}
            </th>
            <th scope="col" className={cn(TH, "pr-5 text-right")}>
              <span className="sr-only">{t("columns.actions")}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {types.data.map((row, index) => (
            <TypeRow
              key={row.key}
              admin={admin}
              row={row}
              index={index}
              stages={activeStages}
              rowProps={drag.rowProps(index, true)}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TypeRow({
  admin,
  row,
  index,
  stages,
  rowProps,
}: {
  admin: InterviewTypesAdmin;
  row: AdminInterviewType;
  index: number;
  stages: readonly AdminReportStageType[];
  rowProps: object;
}) {
  const t = useTranslations("admin.interviewTypes");
  const status = typeStatus(row);
  const action = typeAction(row);
  const stage = admin.pendingStage[row.key] ?? row.report_stage_type;

  return (
    <tr
      data-slot="interview-type-row"
      data-key={row.key}
      className="border-t border-border data-[dragging]:opacity-50"
      {...rowProps}
    >
      <td className="py-3 pr-2 pl-5">
        <Grip
          label={t("types.moveLabel", { name: row.name_en })}
          onMove={(delta) => admin.moveType(index, delta)}
        />
      </td>
      <th scope="row" className="p-3 text-left">
        <span className="block font-semibold">{row.name_en}</span>
        <span className="block font-numeric text-xs font-medium text-muted-foreground">
          {row.key}
        </span>
      </th>
      <td className="p-3" lang="pt-BR">
        {row.name_pt_br}
      </td>
      <td className="p-3">
        <select
          data-slot="type-stage-select"
          aria-label={t("types.stageSelectLabel", { name: row.name_en })}
          className={SELECT}
          value={stage}
          disabled={row.is_system}
          title={row.is_system ? t("types.systemStage") : undefined}
          onChange={(event) => admin.remap(row, event.target.value)}
        >
          {stages.map((option) => (
            <option key={option.key} value={option.key}>
              {admin.name(option)}
            </option>
          ))}
        </select>
      </td>
      <td className="p-3 text-right font-numeric">{row.events}</td>
      <td className="p-3">
        <span
          data-slot="type-status"
          className={cn(
            "inline-flex h-[22px] items-center rounded-full px-2 text-[11px] font-semibold whitespace-nowrap",
            PILL[status],
          )}
        >
          {t(`status.${status}`)}
        </span>
      </td>
      <td className="py-3 pr-5 pl-3 text-right whitespace-nowrap">
        <button
          type="button"
          className="mr-3.5 border-0 bg-transparent p-0 font-semibold text-primary hover:text-accent-foreground"
          onClick={() => admin.setSheet({ kind: "type", row })}
        >
          {t("actions.edit")}
        </button>
        {action ? (
          <button
            type="button"
            data-action={`${action}-interview-type`}
            className={cn(
              LINK_BTN,
              action === "delete" && "text-[var(--destructive-text)]",
            )}
            onClick={() =>
              action === "delete"
                ? admin.setConfirm({ kind: "type", row })
                : admin.setArchived({ kind: "type", row }, action === "archive")
            }
          >
            {t(`actions.${action}`)}
          </button>
        ) : null}
      </td>
    </tr>
  );
}

function StagesTable({ admin }: { admin: InterviewTypesAdmin }) {
  const t = useTranslations("admin.interviewTypes");
  const [show, setShow] = useState<"active" | "all">("all");
  const drag = useRowDrag((from, to) => admin.moveStage(from, to - from));
  const { stages, types } = admin;

  if (types.isError || stages.isError) {
    return (
      <Failed
        onRetry={() => {
          void types.refetch();
          void stages.refetch();
        }}
      />
    );
  }
  if (!stages.data || !types.data) return <Loading />;
  const typeNames = new Map(types.data.map((row) => [row.key, row.name_en]));

  return (
    <>
      <div
        role="group"
        aria-label={t("stages.filterLabel")}
        className="flex flex-wrap gap-2"
      >
        {(
          [
            ["active", t("stages.filterActive")],
            ["all", t("stages.filterAll")],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={show === value}
            onClick={() => setShow(value)}
            className={cn(
              "inline-flex h-9 items-center rounded-full border px-3 text-sm font-medium",
              show === value
                ? "border-primary bg-primary-muted font-semibold text-accent-foreground"
                : "border-border-strong bg-background text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto rounded-[20px] bg-surface shadow-card">
        <table
          data-slot="stage-types-table"
          className="w-full min-w-[960px] border-collapse text-sm"
        >
          <thead>
            <tr>
              <th scope="col" className={cn(TH, "w-7 pl-5")}>
                <span className="sr-only">{t("columns.order")}</span>
              </th>
              <th scope="col" className={TH}>
                {t("columns.stage")}
              </th>
              <th scope="col" className={TH}>
                {t("columns.pt")}
              </th>
              <th scope="col" className={TH}>
                {t("columns.topics")}
              </th>
              <th scope="col" className={TH}>
                {t("columns.preFilledBy")}
              </th>
              <th scope="col" className={cn(TH, "text-right")}>
                {t("columns.reports")}
              </th>
              <th scope="col" className={TH}>
                {t("columns.status")}
              </th>
              <th scope="col" className={cn(TH, "pr-5 text-right")}>
                <span className="sr-only">{t("columns.actions")}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {stages.data.map((row, index) =>
              show === "active" && row.archived ? null : (
                <StageRow
                  key={row.key}
                  admin={admin}
                  row={row}
                  index={index}
                  usedBy={row.pre_filled_by.map(
                    (key) => typeNames.get(key) ?? key,
                  )}
                  rowProps={drag.rowProps(index, !row.is_system)}
                />
              ),
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}

function StageRow({
  admin,
  row,
  index,
  usedBy,
  rowProps,
}: {
  admin: InterviewTypesAdmin;
  row: AdminReportStageType;
  index: number;
  usedBy: string[];
  rowProps: object;
}) {
  const t = useTranslations("admin.interviewTypes");
  const status = stageStatus(row);
  const action = stageAction(row);
  const locked = action === "archive" && row.pre_filled_by.length > 0;
  const { shown, more } = topicsPreview(row, "en");

  return (
    <tr
      data-slot="stage-type-row"
      data-key={row.key}
      className="border-t border-border data-[dragging]:opacity-50"
      {...rowProps}
    >
      <td className="py-3 pr-2 pl-5">
        <Grip
          label={t("types.moveLabel", { name: row.name_en })}
          onMove={(delta) => admin.moveStage(index, delta)}
          disabled={row.is_system}
        />
      </td>
      <th scope="row" className="p-3 text-left">
        <span className="block font-semibold">{row.name_en}</span>
        <span className="block font-numeric text-xs font-medium text-muted-foreground">
          {row.key}
        </span>
      </th>
      <td className="p-3" lang="pt-BR">
        {row.name_pt_br}
      </td>
      <td className="max-w-[300px] p-3">
        <span className="text-[13px] text-foreground">
          {shown.length > 0 ? shown.join(" · ") : t("stages.noTopics")}
        </span>
        {more > 0 ? (
          <span className="text-[13px] text-muted-foreground">
            {" "}
            {t("stages.moreTopics", { count: more })}
          </span>
        ) : null}
      </td>
      <td className="p-3">
        {usedBy.length > 0 ? (
          usedBy.join(", ")
        ) : (
          <>
            <span aria-hidden="true">—</span>
            <span className="sr-only">{t("stages.noPreFill")}</span>
          </>
        )}
      </td>
      <td className="p-3 text-right font-numeric">{row.reports}</td>
      <td className="p-3">
        <span
          data-slot="stage-status"
          className={cn(
            "inline-flex h-[22px] items-center rounded-full px-2 text-[11px] font-semibold whitespace-nowrap",
            PILL[status],
          )}
        >
          {t(`status.${status}`)}
        </span>
      </td>
      <td className="py-3 pr-5 pl-3 text-right whitespace-nowrap">
        <button
          type="button"
          className="mr-3.5 border-0 bg-transparent p-0 font-semibold text-primary hover:text-accent-foreground"
          onClick={() => admin.setSheet({ kind: "stage", row })}
        >
          {t("actions.edit")}
        </button>
        {action ? (
          <button
            type="button"
            data-action={`${action}-stage-type`}
            aria-disabled={locked || undefined}
            title={
              locked
                ? t("stages.locked", { names: usedBy.join(", ") })
                : undefined
            }
            className={cn(
              LINK_BTN,
              action === "delete" && "text-[var(--destructive-text)]",
              locked && "cursor-not-allowed opacity-40",
            )}
            onClick={() => {
              if (locked) return;
              if (action === "delete") {
                admin.setConfirm({ kind: "stage", row });
              } else {
                admin.setArchived({ kind: "stage", row }, action === "archive");
              }
            }}
          >
            {t(`actions.${action}`)}
          </button>
        ) : null}
      </td>
    </tr>
  );
}

function DesktopSheets({ admin }: { admin: InterviewTypesAdmin }) {
  const t = useTranslations("admin.interviewTypes");
  const { sheet, confirm } = admin;
  const close = () => admin.setSheet(null);
  const typeNames = new Map(
    (admin.types.data ?? []).map((row) => [row.key, admin.name(row)]),
  );

  return (
    <>
      <Dialog open={sheet !== null} onOpenChange={(open) => !open && close()}>
        {sheet ? (
          <DialogContent
            aria-describedby={undefined}
            showCloseButton={false}
            className="flex max-h-[860px] w-[600px] flex-col gap-[18px] rounded-[20px] border-0 bg-surface px-7 pt-6 pb-0 shadow-elevated sm:max-w-[600px]"
          >
            <DialogTitle className="m-0 text-xl font-bold tracking-[-0.01em]">
              {sheet.kind === "type"
                ? sheet.row
                  ? t("typeEdit.editTitle")
                  : t("typeEdit.newTitle")
                : sheet.row
                  ? t("stageEdit.editTitle")
                  : t("stageEdit.newTitle")}
            </DialogTitle>
            {sheet.kind === "type" ? (
              <InterviewTypeForm
                row={sheet.row}
                stages={admin.stages.data ?? []}
                phone={false}
                pending={admin.busy}
                onCancel={close}
                onSave={async (data) => {
                  const refusal = await admin.saveType(sheet.row, data);
                  if (!refusal) close();
                  return refusal;
                }}
              />
            ) : (
              <StageTypeForm
                row={sheet.row}
                usedBy={
                  sheet.row
                    ? usedByWords(sheet.row, typeNames, (key, values) =>
                        t(key, values),
                      )
                    : null
                }
                phone={false}
                pending={admin.busy}
                onCancel={close}
                onSave={async (data) => {
                  const refusal = await admin.saveStage(sheet.row, data);
                  if (!refusal) close();
                  return refusal;
                }}
              />
            )}
          </DialogContent>
        ) : null}
      </Dialog>

      <AlertDialog
        open={confirm !== null}
        onOpenChange={(open) => !open && admin.setConfirm(null)}
      >
        {confirm ? (
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>
                {t("confirmDelete.title", { name: admin.name(confirm.row) })}
              </AlertDialogTitle>
              <AlertDialogDescription>
                {t("confirmDelete.body")}
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>{t("confirmDelete.cancel")}</AlertDialogCancel>
              <AlertDialogAction
                variant="destructive"
                data-action="confirm-delete-type"
                onClick={() => {
                  void admin.remove(confirm);
                  admin.setConfirm(null);
                }}
              >
                {t("confirmDelete.confirm")}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        ) : null}
      </AlertDialog>
    </>
  );
}
