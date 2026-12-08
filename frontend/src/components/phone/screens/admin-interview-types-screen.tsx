"use client";

import { useRef } from "react";
import { MoreHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";

import { InterviewTypeForm } from "@/components/admin/interview-types/interview-type-form";
import {
  SubTabs,
  type InterviewTypesTab,
} from "@/components/admin/interview-types/interview-types-desktop";
import {
  stageAction,
  stageStatus,
  topicsPreview,
  typeAction,
  typeStatus,
  usedByWords,
  type RowStatus,
} from "@/components/admin/interview-types/interview-types-view";
import { StageTypeForm } from "@/components/admin/interview-types/stage-type-form";
import type { InterviewTypesAdmin } from "@/components/admin/interview-types/use-interview-types-admin";
import { PhoneConfirmSheet } from "@/components/phone/phone-confirm-sheet";
import {
  PhoneLoadable,
  PhoneSkeleton,
  PhoneSkeletonCard,
} from "@/components/phone/phone-load";
import { PhonePill, type PhonePillTone } from "@/components/phone/phone-pill";
import { fromQuery } from "@/components/phone/phone-query-load";
import {
  PhoneSheet,
  PhoneSheetFrame,
  PhoneSheetTitle,
} from "@/components/phone/phone-sheet";
import { PhoneAlertCard } from "@/components/phone/phone-state-card";
import type {
  AdminInterviewType,
  AdminReportStageType,
} from "@/services/types/admin";

const TONE: Record<RowStatus, PhonePillTone | undefined> = {
  system: undefined,
  archived: undefined,
  new: "pri",
  active: "pri",
};

/**
 * AdminTypes / AdminStages below md (ADR-0029, R-021, R-022), under
 * `AdminPhoneHeader`, which heads them "Interview types" with the tab's
 * lead and the admin chips. The two sub-tabs (links), the count and New,
 * what the last action did, one card per row and the board's hint. A type's
 * stage select saves at once and says what changed; ⋯ opens the row's
 * actions (Edit, Move up, Move down, Archive / Restore / Delete). The edit
 * sheets (AdminTypeEdit, AdminStageEdit) and the delete confirmation sit on
 * top; a refusal is said once, in place.
 */
export function AdminInterviewTypesScreen({
  admin,
  tab,
}: {
  admin: InterviewTypesAdmin;
  tab: InterviewTypesTab;
}) {
  const t = useTranslations("admin.interviewTypes");
  const typesTab = tab === "types";
  const newButton = useRef<HTMLButtonElement>(null);

  return (
    <div
      data-slot="phone-admin-interview-types"
      data-tab={tab}
      className="ph-app ph-it-body"
    >
      <SubTabs tab={tab} phone />
      {typesTab ? (
        <TypesList admin={admin} newButton={newButton} />
      ) : (
        <StagesList admin={admin} newButton={newButton} />
      )}
      <p className="ph-hint">{typesTab ? t("types.hint") : t("stages.hint")}</p>
      <PhoneSheets admin={admin} fallbackFocus={newButton} />
    </div>
  );
}

function Notice({ admin }: { admin: InterviewTypesAdmin }) {
  if (!admin.notice) return null;
  return (
    <p
      role={admin.notice.tone}
      data-slot="interview-types-notice"
      data-tone={admin.notice.tone}
      className="ph-it-notice"
    >
      {admin.notice.text}
    </p>
  );
}

/** Both lists load together: either failing fails the screen, Retry refetches both. */
function bothLists(admin: InterviewTypesAdmin) {
  const { types, stages } = admin;
  return {
    isError: types.isError || stages.isError,
    error: types.error ?? stages.error,
    isFetching: types.isFetching || stages.isFetching,
    refetch: () => Promise.all([types.refetch(), stages.refetch()]),
  };
}

function Loading() {
  const t = useTranslations("admin.interviewTypes");
  return (
    <PhoneSkeleton label={t("load.loading")}>
      <PhoneSkeletonCard className="h-[120px]" />
      <PhoneSkeletonCard className="h-[120px]" />
      <PhoneSkeletonCard className="h-[120px]" />
    </PhoneSkeleton>
  );
}

function TypesList({
  admin,
  newButton,
}: {
  admin: InterviewTypesAdmin;
  newButton: React.RefObject<HTMLButtonElement | null>;
}) {
  const t = useTranslations("admin.interviewTypes");
  const load = fromQuery({
    ...bothLists(admin),
    data:
      admin.types.data && admin.stages.data
        ? { rows: admin.types.data, stages: admin.stages.data }
        : undefined,
  });

  return (
    <PhoneLoadable
      state={load}
      loading={<Loading />}
      error={(failure) => (
        <PhoneAlertCard
          title={t("load.errorTitle")}
          body={t("load.errorBody")}
          retryLabel={t("load.retry")}
          onRetry={failure.onRetry}
          retrying={failure.retrying}
        />
      )}
    >
      {({ rows, stages }) => {
        const active = stages.filter((stage) => !stage.archived);
        return (
          <>
            <div className="ph-it-count">
              <span className="ph-mono" data-slot="types-count">
                {t("types.count", { count: rows.length })}
              </span>
              <button
                ref={newButton}
                type="button"
                data-action="new-interview-type"
                className="ph-btn ph-pri ph-sm"
                onClick={() => admin.setSheet({ kind: "type", row: null })}
              >
                {t("types.new")}
              </button>
            </div>
            <Notice admin={admin} />
            <ul data-slot="interview-types" className="ph-it-list">
              {rows.map((row) => (
                <TypeCard
                  key={row.key}
                  admin={admin}
                  row={row}
                  stages={active}
                />
              ))}
            </ul>
          </>
        );
      }}
    </PhoneLoadable>
  );
}

function TypeCard({
  admin,
  row,
  stages,
}: {
  admin: InterviewTypesAdmin;
  row: AdminInterviewType;
  stages: readonly AdminReportStageType[];
}) {
  const t = useTranslations("admin.interviewTypes");
  const status = typeStatus(row);
  const selectId = `type-stage-${row.key}`;

  return (
    <li
      data-slot="interview-type-card"
      data-key={row.key}
      className="ph-card ph-it-card"
    >
      <div className="ph-it-head">
        <span className="ph-it-main">
          <span className="ph-it-name">{row.name_en}</span>
          <span className="ph-hint ph-it-sub">
            {t("types.sub", {
              pt: row.name_pt_br,
              key: row.key,
              events: row.events,
            })}
          </span>
        </span>
        <PhonePill tone={TONE[status]}>{t(`status.${status}`)}</PhonePill>
        <MoreButton
          label={t("actions.sheetLabel", { name: row.name_en })}
          onClick={() => admin.setMenu({ kind: "type", row })}
        />
      </div>
      <div className="ph-it-prefill">
        <label className="ph-hint" htmlFor={selectId}>
          {t("types.preFills")}
        </label>
        <select
          id={selectId}
          data-slot="type-stage-select"
          className="ph-it-select"
          value={admin.pendingStage[row.key] ?? row.report_stage_type}
          disabled={row.is_system}
          aria-describedby={row.is_system ? `${selectId}-h` : undefined}
          onChange={(event) => admin.remap(row, event.target.value)}
        >
          {stages.map((stage) => (
            <option key={stage.key} value={stage.key}>
              {admin.name(stage)}
            </option>
          ))}
        </select>
        {row.is_system ? (
          <span id={`${selectId}-h`} className="ph-sr">
            {t("types.systemStage")}
          </span>
        ) : null}
      </div>
    </li>
  );
}

function StagesList({
  admin,
  newButton,
}: {
  admin: InterviewTypesAdmin;
  newButton: React.RefObject<HTMLButtonElement | null>;
}) {
  const t = useTranslations("admin.interviewTypes");
  const load = fromQuery({
    ...bothLists(admin),
    data:
      admin.types.data && admin.stages.data
        ? { rows: admin.stages.data, types: admin.types.data }
        : undefined,
  });

  return (
    <PhoneLoadable
      state={load}
      loading={<Loading />}
      error={(failure) => (
        <PhoneAlertCard
          title={t("load.errorTitle")}
          body={t("load.errorBody")}
          retryLabel={t("load.retry")}
          onRetry={failure.onRetry}
          retrying={failure.retrying}
        />
      )}
    >
      {({ rows, types }) => {
        const names = new Map(types.map((row) => [row.key, row.name_en]));
        const archived = rows.filter((row) => row.archived).length;
        return (
          <>
            <div className="ph-it-count">
              <span className="ph-mono" data-slot="stages-count">
                {t("stages.count", {
                  active: rows.length - archived,
                  archived,
                })}
              </span>
              <button
                ref={newButton}
                type="button"
                data-action="new-stage-type"
                className="ph-btn ph-pri ph-sm"
                onClick={() => admin.setSheet({ kind: "stage", row: null })}
              >
                {t("stages.new")}
              </button>
            </div>
            <Notice admin={admin} />
            <ul data-slot="stage-types" className="ph-it-list">
              {rows.map((row) => (
                <StageCard
                  key={row.key}
                  admin={admin}
                  row={row}
                  names={names}
                />
              ))}
            </ul>
          </>
        );
      }}
    </PhoneLoadable>
  );
}

function StageCard({
  admin,
  row,
  names,
}: {
  admin: InterviewTypesAdmin;
  row: AdminReportStageType;
  names: ReadonlyMap<string, string>;
}) {
  const t = useTranslations("admin.interviewTypes");
  const status = stageStatus(row);
  const { shown, more } = topicsPreview(row, "en");
  const list = `${shown.join(", ")}${more > 0 ? "…" : ""}`;

  return (
    <li
      data-slot="stage-type-card"
      data-key={row.key}
      className="ph-card ph-it-card ph-it-card-stage"
    >
      <div className="ph-it-head">
        <span className="ph-it-main">
          <span className="ph-it-name">{row.name_en}</span>
          <span className="ph-hint ph-it-sub">
            {t("stages.sub", { pt: row.name_pt_br, key: row.key })}
          </span>
        </span>
        <PhonePill tone={TONE[status]}>{t(`status.${status}`)}</PhonePill>
        <MoreButton
          label={t("actions.sheetLabel", { name: row.name_en })}
          onClick={() => admin.setMenu({ kind: "stage", row })}
        />
      </div>
      <p className="ph-hint ph-it-topics-line" data-slot="stage-topics-line">
        {row.topics.length > 0
          ? t("stages.topicsSummary", { count: row.topics.length, list })
          : t("stages.noTopics")}
      </p>
      <p className="ph-hint" data-slot="stage-used-line">
        {usedByWords(row, names, (key, values) => t(key, values))}
      </p>
    </li>
  );
}

function MoreButton({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      aria-haspopup="dialog"
      className="ph-it-more"
      onClick={onClick}
    >
      <MoreHorizontal size={18} aria-hidden="true" />
    </button>
  );
}

function PhoneSheets({
  admin,
  fallbackFocus,
}: {
  admin: InterviewTypesAdmin;
  fallbackFocus: React.RefObject<HTMLButtonElement | null>;
}) {
  const t = useTranslations("admin.interviewTypes");
  const { sheet, menu, confirm } = admin;
  const closeSheet = () => admin.setSheet(null);
  const typeNames = new Map(
    (admin.types.data ?? []).map((row) => [row.key, admin.name(row)]),
  );

  return (
    <>
      <RowActions admin={admin} fallbackFocus={fallbackFocus} />

      <PhoneSheetFrame
        open={sheet !== null}
        onOpenChange={(open) => !open && closeSheet()}
        fallbackFocus={fallbackFocus}
        className="ph-it-sheet"
      >
        <span className="ph-grab" aria-hidden="true" />
        {sheet ? (
          <>
            <PhoneSheetTitle className="ph-h2 ph-it-sheet-title">
              {sheet.kind === "type"
                ? sheet.row
                  ? t("typeEdit.editTitle")
                  : t("typeEdit.newTitle")
                : sheet.row
                  ? t("stageEdit.editTitle")
                  : t("stageEdit.newTitle")}
            </PhoneSheetTitle>
            {sheet.kind === "type" ? (
              <InterviewTypeForm
                row={sheet.row}
                stages={admin.stages.data ?? []}
                phone
                pending={admin.busy}
                onCancel={closeSheet}
                onSave={async (data) => {
                  const refusal = await admin.saveType(sheet.row, data);
                  if (!refusal) closeSheet();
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
                phone
                pending={admin.busy}
                onCancel={closeSheet}
                onSave={async (data) => {
                  const refusal = await admin.saveStage(sheet.row, data);
                  if (!refusal) closeSheet();
                  return refusal;
                }}
              />
            )}
          </>
        ) : null}
      </PhoneSheetFrame>

      <PhoneConfirmSheet
        open={confirm !== null && menu === null}
        onOpenChange={(open) => !open && admin.setConfirm(null)}
        title={
          confirm
            ? t("confirmDelete.title", { name: admin.name(confirm.row) })
            : ""
        }
        description={t("confirmDelete.body")}
        cancelLabel={t("confirmDelete.cancel")}
        confirmLabel={t("confirmDelete.confirm")}
        pendingLabel={t("confirmDelete.pending")}
        pending={admin.busy}
        fallbackFocus={fallbackFocus}
        confirmAction="confirm-delete-type"
        onConfirm={() => {
          if (!confirm) return;
          void admin.remove(confirm).then(() => admin.setConfirm(null));
        }}
      />
    </>
  );
}

/** ⋯ on a card: Edit, Move up / down, then Archive, Restore or Delete. */
function RowActions({
  admin,
  fallbackFocus,
}: {
  admin: InterviewTypesAdmin;
  fallbackFocus: React.RefObject<HTMLButtonElement | null>;
}) {
  const t = useTranslations("admin.interviewTypes");
  const { menu } = admin;
  const close = () => admin.setMenu(null);
  if (!menu) return null;
  const rows: readonly { key: string; is_system: boolean }[] =
    menu.kind === "type"
      ? (admin.types.data ?? [])
      : (admin.stages.data ?? []).filter((row) => !row.is_system);
  const index = rows.findIndex((row) => row.key === menu.row.key);
  const action =
    menu.kind === "type" ? typeAction(menu.row) : stageAction(menu.row);
  const locked =
    menu.kind === "stage" &&
    action === "archive" &&
    menu.row.pre_filled_by.length > 0;
  const move = (delta: number) => {
    const all =
      menu.kind === "type"
        ? (admin.types.data ?? [])
        : (admin.stages.data ?? []);
    const at = all.findIndex((row) => row.key === menu.row.key);
    if (menu.kind === "type") admin.moveType(at, delta);
    else admin.moveStage(at, delta);
    close();
  };
  const canMove = menu.kind === "type" || !menu.row.is_system;

  return (
    <PhoneSheet
      open
      onOpenChange={(open) => !open && close()}
      title={admin.name(menu.row)}
      showClose
      fallbackFocus={fallbackFocus}
      className="ph-it-sheet"
    >
      <div
        role="group"
        aria-label={t("actions.sheetLabel", { name: admin.name(menu.row) })}
        className="ph-it-actions"
      >
        <button
          type="button"
          className="ph-btn ph-sec"
          data-action="edit-row"
          onClick={() => {
            const target = menu;
            close();
            admin.setSheet(
              target.kind === "type"
                ? { kind: "type", row: target.row }
                : { kind: "stage", row: target.row },
            );
          }}
        >
          {t("actions.edit")}
        </button>
        {canMove ? (
          <>
            <button
              type="button"
              className="ph-btn ph-sec"
              data-action="move-up"
              aria-disabled={index <= 0 || undefined}
              onClick={() => index > 0 && move(-1)}
            >
              {t("actions.moveUp")}
            </button>
            <button
              type="button"
              className="ph-btn ph-sec"
              data-action="move-down"
              aria-disabled={index >= rows.length - 1 || undefined}
              onClick={() => index < rows.length - 1 && move(1)}
            >
              {t("actions.moveDown")}
            </button>
          </>
        ) : null}
        {action ? (
          <button
            type="button"
            className={action === "delete" ? "ph-btn ph-dan" : "ph-btn ph-sec"}
            data-action={`${action}-row`}
            aria-disabled={locked || undefined}
            aria-describedby={locked ? "ph-it-locked" : undefined}
            onClick={() => {
              if (locked) return;
              const target = menu;
              close();
              if (action === "delete") admin.setConfirm(target);
              else admin.setArchived(target, action === "archive");
            }}
          >
            {t(`actions.${action}`)}
          </button>
        ) : null}
        {locked && menu.kind === "stage" ? (
          <p id="ph-it-locked" className="ph-hint">
            {t("stages.locked", {
              names: menu.row.pre_filled_by
                .map(
                  (key) =>
                    admin.types.data?.find((row) => row.key === key)?.name_en ??
                    key,
                )
                .join(", "),
            })}
          </p>
        ) : null}
      </div>
    </PhoneSheet>
  );
}
