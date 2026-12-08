"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AxiosError } from "axios";

import { moveKey } from "@/components/admin/interview-types/type-key";
import {
  useAdminInterviewTypes,
  useAdminReportStageTypes,
  useInterviewTypeAction,
  useReportStageTypeAction,
} from "@/hooks/use-interview-types";
import { useIsPhone } from "@/hooks/use-is-phone";
import { getApiError } from "@/lib/api-client";
import type {
  AdminInterviewType,
  AdminReportStageType,
  InterviewTypeCreate,
  ReportStageTypeCreate,
} from "@/services/types/admin";

/** What the page says after an action: done (`status`) or refused (`alert`, phone). */
export interface AdminTypesNotice {
  tone: "status" | "alert";
  text: string;
}

/** The sheet open over the tab: a new row, or the row being edited. */
export type AdminTypesSheet =
  | { kind: "type"; row: AdminInterviewType | null }
  | { kind: "stage"; row: AdminReportStageType | null }
  | null;

/** A row an action menu, or a delete confirmation, is about. */
export type AdminTypesTarget =
  | { kind: "type"; row: AdminInterviewType }
  | { kind: "stage"; row: AdminReportStageType }
  | null;

type Named = { name_en: string; name_pt_br: string };

/**
 * The Interview types admin tab's state, shared by both widths (ADR-0029,
 * R-021, R-022): the two lists, the sheet, the action menu, the delete
 * confirmation, and every write. A remap saves at once and says what
 * changed; a refusal is a toast at md and up, said once in place below.
 */
export function useInterviewTypesAdmin() {
  const t = useTranslations("admin.interviewTypes");
  const locale = useLocale();
  const isPhone = useIsPhone();
  const types = useAdminInterviewTypes();
  const stages = useAdminReportStageTypes();
  const typeAction = useInterviewTypeAction({ toastError: !isPhone });
  const stageAction = useReportStageTypeAction({ toastError: !isPhone });
  const [notice, setNotice] = useState<AdminTypesNotice | null>(null);
  const [sheet, setSheet] = useState<AdminTypesSheet>(null);
  const [menu, setMenu] = useState<AdminTypesTarget>(null);
  const [confirm, setConfirm] = useState<AdminTypesTarget>(null);
  const [pendingStage, setPendingStage] = useState<Record<string, string>>({});

  const name = (row: Named) =>
    locale === "pt-BR" ? row.name_pt_br : row.name_en;
  const done = (text: string) => setNotice({ tone: "status", text });
  const refused = (error: AxiosError) => {
    // At md and up the toast says it; below, the page does, once.
    if (isPhone) setNotice({ tone: "alert", text: getApiError(error) });
    else setNotice(null);
  };

  const stageName = (key: string) => {
    const stage = stages.data?.find((row) => row.key === key);
    return stage ? name(stage) : key;
  };

  /**
   * The stage select on a row: saves at once and says what changed. Each
   * remap settles on its own promise: TanStack Query runs `mutate`'s
   * callbacks for the latest call only, so a second row remapped before
   * the first settles would leave the first one pending and unsaid.
   */
  const remap = (row: AdminInterviewType, stageKey: string) => {
    if (stageKey === row.report_stage_type) return;
    setPendingStage((map) => ({ ...map, [row.key]: stageKey }));
    typeAction
      .mutateAsync({
        kind: "update",
        key: row.key,
        data: { report_stage_type: stageKey },
      })
      .then(
        () =>
          done(
            t("types.remapped", {
              name: name(row),
              stage: stageName(stageKey),
            }),
          ),
        refused,
      )
      .finally(() =>
        setPendingStage((map) => {
          const next = { ...map };
          delete next[row.key];
          return next;
        }),
      );
  };

  const moveType = (index: number, delta: number) => {
    const rows = types.data ?? [];
    const keys = moveKey(
      rows.map((row) => row.key),
      index,
      delta,
    );
    const row = rows[index];
    if (!row || keys[index] === row.key) return;
    typeAction.mutate(
      { kind: "reorder", keys },
      {
        onSuccess: () =>
          done(
            t("done.moved", {
              name: name(row),
              position: keys.indexOf(row.key) + 1,
            }),
          ),
        onError: refused,
      },
    );
  };

  const moveStage = (index: number, delta: number) => {
    const rows = stages.data ?? [];
    const row = rows[index];
    if (!row || row.is_system) return;
    const movable = rows.filter((other) => !other.is_system);
    const from = movable.findIndex((other) => other.key === row.key);
    const keys = moveKey(
      movable.map((other) => other.key),
      from,
      delta,
    );
    if (keys[from] === row.key) return;
    stageAction.mutate(
      { kind: "reorder", keys },
      {
        onSuccess: () =>
          done(
            t("done.moved", {
              name: name(row),
              position: keys.indexOf(row.key) + 1,
            }),
          ),
        onError: refused,
      },
    );
  };

  /** Archive or restore a row; Delete goes through `confirm`. */
  const setArchived = (target: NonNullable<AdminTypesTarget>, on: boolean) => {
    const kind = on ? "archive" : "restore";
    const after = {
      onSuccess: () =>
        done(
          t(on ? "done.archived" : "done.restored", {
            name: name(target.row),
          }),
        ),
      onError: refused,
    };
    if (target.kind === "type") {
      typeAction.mutate({ kind, key: target.row.key }, after);
    } else {
      stageAction.mutate({ kind, key: target.row.key }, after);
    }
  };

  /** After the confirmation: resolves with the refusal's words, if any. */
  const remove = (target: NonNullable<AdminTypesTarget>) =>
    new Promise<string | void>((resolve) => {
      const after = {
        onSuccess: () => {
          done(t("done.deleted", { name: name(target.row) }));
          resolve();
        },
        onError: (error: AxiosError) => {
          refused(error);
          resolve(getApiError(error));
        },
      };
      if (target.kind === "type") {
        typeAction.mutate({ kind: "delete", key: target.row.key }, after);
      } else {
        stageAction.mutate({ kind: "delete", key: target.row.key }, after);
      }
    });

  /** The type sheet's save: resolves with the refusal's words, if any. */
  const saveType = (
    row: AdminInterviewType | null,
    data: InterviewTypeCreate,
  ) =>
    new Promise<string | void>((resolve) => {
      typeAction.mutate(
        row ? { kind: "update", key: row.key, data } : { kind: "create", data },
        {
          onSuccess: () => {
            const label = locale === "pt-BR" ? data.name_pt_br : data.name_en;
            done(t(row ? "done.saved" : "done.created", { name: label }));
            resolve();
          },
          onError: (error) => resolve(getApiError(error)),
        },
      );
    });

  /** The stage sheet's save: resolves with the refusal's words, if any. */
  const saveStage = (
    row: AdminReportStageType | null,
    data: ReportStageTypeCreate,
  ) =>
    new Promise<string | void>((resolve) => {
      stageAction.mutate(
        row ? { kind: "update", key: row.key, data } : { kind: "create", data },
        {
          onSuccess: () => {
            const label = locale === "pt-BR" ? data.name_pt_br : data.name_en;
            done(t(row ? "done.saved" : "done.created", { name: label }));
            resolve();
          },
          onError: (error) => resolve(getApiError(error)),
        },
      );
    });

  return {
    isPhone,
    locale,
    types,
    stages,
    notice,
    sheet,
    setSheet,
    menu,
    setMenu,
    confirm,
    setConfirm,
    pendingStage,
    busy: typeAction.isPending || stageAction.isPending,
    name,
    stageName,
    remap,
    moveType,
    moveStage,
    setArchived,
    remove,
    saveType,
    saveStage,
  };
}

export type InterviewTypesAdmin = ReturnType<typeof useInterviewTypesAdmin>;
