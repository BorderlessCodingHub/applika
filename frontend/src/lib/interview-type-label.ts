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
 * A row always names its type, short labels included, so an admin's rename
 * reaches every surface. The message files are only the fallback for a key
 * with no row yet (the first answer has not landed): a seed's full name
 * (`timeline.interviewType.*`) or chart label
 * (`timeline.interviewTypeShort.*`); any other key reads as itself.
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
 * absent. A key with no row: its seed's full name from the message files,
 * else the key.
 */
export function interviewTypeName(
  key: string | null | undefined,
  locale: Locale = getTranslatorLocale(),
): string {
  const resolved = key || "unknown";
  const row = byKey.get(resolved);
  if (row) return rowName(row, locale);
  return isSeededInterviewType(resolved) ? seedLabel(resolved) : resolved;
}

/**
 * A compact name for a chart axis: the type's name from the table, so a
 * rename reaches the charts. A seed with no row yet keeps its short label
 * from the message files ("Screening").
 */
export function interviewTypeShortName(
  key: string | null | undefined,
  locale: Locale = getTranslatorLocale(),
): string {
  const resolved = key || "unknown";
  if (!byKey.has(resolved) && isSeededInterviewType(resolved)) {
    return seedLabel(resolved, "interviewTypeShort");
  }
  return interviewTypeName(resolved, locale);
}

function seedLabel(
  key: SeededInterviewType,
  set: "interviewType" | "interviewTypeShort" = "interviewType",
): string {
  return word(`timeline.${set}.${key}`);
}
