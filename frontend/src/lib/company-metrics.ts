/** Points from the average still read as "on the average" (ADR-0032). */
export const NEAR_AVERAGE = 5;

export type ScoreStanding = "above" | "near" | "below";

/** Where a score stands against the average of every company. */
export function scoreStanding(score: number, average: number): ScoreStanding {
  const gap = score - average;
  return gap > NEAR_AVERAGE ? "above" : gap < -NEAR_AVERAGE ? "below" : "near";
}

/** The dashboard's Companies card shows this many of the top ten. */
export const TOP_COMPANIES_SHOWN = 3;

/**
 * `count` of `rows`, drawn without repeats by `seed` (0 ≤ seed < 1): the
 * same seed draws the same ones, so a re-render keeps the card still and
 * a new visit draws again.
 */
export function drawCompanies<T>(
  rows: readonly T[],
  seed: number,
  count = TOP_COMPANIES_SHOWN,
): T[] {
  // mulberry32: a small seeded generator, enough to shuffle ten rows.
  let state = Math.floor(seed * 2 ** 32);
  const next = () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const pool = [...rows];
  const drawn: T[] = [];
  while (drawn.length < count && pool.length > 0) {
    drawn.push(pool.splice(Math.floor(next() * pool.length), 1)[0]);
  }
  return drawn;
}
