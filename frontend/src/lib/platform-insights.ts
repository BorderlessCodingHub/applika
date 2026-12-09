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
 * What the card shows: the platforms the user used most (`used`), those
 * filled up with the best overall (`mixed`), or only the best overall
 * because the user applied on none (`best`). Each says so in its subtitle.
 */
export type CardPick = "used" | "mixed" | "best";

/**
 * The card's three platforms: the ones the user used most; when they used
 * none, the three best overall. Fewer than three used: the best overall
 * fill the rest. "Best" needs everyone's rate: a platform below the floor,
 * or one nobody applied through, never fills a row.
 */
export function cardPlatforms(rows: readonly PlatformInsight[]): {
  rows: PlatformInsight[];
  pick: CardPick;
} {
  const used = sortPlatforms(
    rows.filter((row) => yourApplications(row) > 0),
    "mostUsed",
  ).slice(0, CARD_PLATFORMS);
  const best = sortPlatforms(
    rows.filter((row) => !used.includes(row) && row.everyone !== null),
    "best",
  ).slice(0, CARD_PLATFORMS - used.length);
  const pick: CardPick =
    used.length === 0 ? "best" : best.length > 0 ? "mixed" : "used";
  return { rows: [...used, ...best], pick };
}
