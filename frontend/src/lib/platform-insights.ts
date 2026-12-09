import type { PlatformInsight } from "@/services/types/statistics";

/** The Insights card's rows (R-031, R-035). */
export const CARD_PLATFORMS = 3;

/** The Platforms page's two orders (R-035): best for everyone is the default. */
export type PlatformSort = "best" | "mostUsed";

/** A rate (0..1) as a whole percentage. */
export function wholePercent(rate: number): number {
  return Math.round(Math.min(1, Math.max(0, rate)) * 100);
}

function yourApplications(row: PlatformInsight): number {
  return row.you?.applications ?? 0;
}

function everyonesRate(row: PlatformInsight): number {
  return row.everyone?.rate ?? -1;
}

function byName(a: PlatformInsight, b: PlatformInsight): number {
  return a.name.localeCompare(b.name);
}

/** Best for everyone first (below the floor last), then the most used by you. */
export function byBest(a: PlatformInsight, b: PlatformInsight): number {
  return (
    everyonesRate(b) - everyonesRate(a) ||
    yourApplications(b) - yourApplications(a) ||
    byName(a, b)
  );
}

/** Most used by you first (never used last), then best for everyone. */
export function byMostUsed(a: PlatformInsight, b: PlatformInsight): number {
  return yourApplications(b) - yourApplications(a) || byBest(a, b);
}

export function sortPlatforms(
  rows: readonly PlatformInsight[],
  sort: PlatformSort,
): PlatformInsight[] {
  return [...rows].sort(sort === "best" ? byBest : byMostUsed);
}

/**
 * The card's three platforms: the ones the user used most; when they used
 * none, the three best overall. Fewer than three used: the best overall
 * fill the rest, so the card always shows three when there are three.
 */
export function cardPlatforms(rows: readonly PlatformInsight[]): {
  rows: PlatformInsight[];
  /** The user applied on none: the card says it shows the best overall. */
  best: boolean;
} {
  const used = sortPlatforms(
    rows.filter((row) => yourApplications(row) > 0),
    "mostUsed",
  ).slice(0, CARD_PLATFORMS);
  const rest = sortPlatforms(
    rows.filter((row) => !used.includes(row)),
    "best",
  ).slice(0, CARD_PLATFORMS - used.length);
  return { rows: [...used, ...rest], best: used.length === 0 };
}
