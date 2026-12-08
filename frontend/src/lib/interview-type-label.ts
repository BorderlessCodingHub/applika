/**
 * The managed interview types, for code that names one (ADR-0029).
 *
 * Interview types are an admin table: the names come from it, in the
 * user's language, and the order is the admins'. `GET /interview-types`
 * lands here through `useInterviewTypes` (`@/hooks/use-interview-types`),
 * which every signed-in page mounts; module-level readers (`stageLabel`,
 * the calendar file, the phone formatters) read this catalog at the moment
 * they are called, as `word()` reads the language. A component that shows
 * a name also subscribes (`useInterviewTypeCatalog`) so a change re-renders
 * it.
 *
 * Fallbacks: a key with no row yet (the first answer has not landed) reads
 * its seed's short label (`timeline.interviewTypeShort.*`) when it is one of
 * the seven seeds, else the key itself.
 */

import {
  isSeededInterviewType,
  type SeededInterviewType,
} from "@/components/timeline/timeline-types";
import type { Locale } from "@/i18n/config";
import { getTranslatorLocale, word } from "@/i18n/translator";
import type { InterviewTypeRow } from "@/services/types/timeline";

let rows: readonly InterviewTypeRow[] = [];
let byKey: ReadonlyMap<string, InterviewTypeRow> = new Map();
const listeners = new Set<() => void>();

function ordered(next: readonly InterviewTypeRow[]): InterviewTypeRow[] {
  return [...next].sort((a, b) => a.sort_order - b.sort_order);
}

/** Replace the catalog (every row, archived ones too) and tell the subscribers. */
export function setInterviewTypeCatalog(
  next: readonly InterviewTypeRow[],
): void {
  rows = ordered(next);
  byKey = new Map(rows.map((row) => [row.key, row]));
  for (const listener of listeners) listener();
}

/** Every row, archived ones too, in the admins' order. */
export function getInterviewTypeCatalog(): readonly InterviewTypeRow[] {
  return rows;
}

export function subscribeInterviewTypeCatalog(
  listener: () => void,
): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The row of `key`, or undefined when the catalog has none. */
export function interviewTypeRow(
  key: string | null | undefined,
): InterviewTypeRow | undefined {
  return key ? byKey.get(key) : undefined;
}

/** The rows the picker offers: the active ones, in the admins' order. */
export function activeInterviewTypes(): InterviewTypeRow[] {
  return rows.filter((row) => !row.archived);
}

/** A row's name in `locale`. */
export function rowName(row: InterviewTypeRow, locale: Locale): string {
  return locale === "pt-BR" ? row.name_pt_br : row.name_en;
}

/**
 * The type's name in the user's language, from the table; `unknown` when
 * absent. A key with no row: its seed's short label, else the key.
 */
export function interviewTypeName(
  key: string | null | undefined,
  locale: Locale = getTranslatorLocale(),
): string {
  const resolved = key || "unknown";
  const row = byKey.get(resolved);
  if (row) return rowName(row, locale);
  return isSeededInterviewType(resolved) ? seedShortLabel(resolved) : resolved;
}

/**
 * A compact name for a chart axis: a seed keeps its short label from the
 * message files ("Screening"); any other type is its name.
 */
export function interviewTypeShortName(
  key: string | null | undefined,
  locale: Locale = getTranslatorLocale(),
): string {
  const resolved = key || "unknown";
  if (isSeededInterviewType(resolved)) return seedShortLabel(resolved);
  return interviewTypeName(resolved, locale);
}

function seedShortLabel(key: SeededInterviewType): string {
  return word(`timeline.interviewTypeShort.${key}`);
}
