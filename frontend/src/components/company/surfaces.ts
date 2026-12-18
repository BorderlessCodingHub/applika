import type { ScoreStanding } from "@/lib/company-metrics";

/** Which tree a company component draws for: below md, or md and up. */
export type CompanyLayout = "phone" | "desktop";

/**
 * A card's corners in each tree: the app's `Card` at md and up (12px),
 * `.ph-card`'s 20px below md. For what stands in for a card (a skeleton, a
 * dashed empty card).
 */
export const CARD_RADIUS: Record<CompanyLayout, string> = {
  desktop: "rounded-xl",
  phone: "rounded-[20px]",
};

/**
 * A card on the company screens, in each tree's own pattern: the app's
 * `Card` at md and up (12px, a border, `shadow-sm`, as the dashboard's
 * cards), the phone board's `.ph-card` below md (20px, the surface, the card
 * shadow and its 16px padding, which a padding utility overrides).
 */
export const CARD_SURFACE: Record<CompanyLayout, string> = {
  desktop: `${CARD_RADIUS.desktop} border bg-card text-card-foreground shadow-sm`,
  phone: "ph-card",
};

/** A small square inside a card (initials, an icon, a rank): `.ph-tile`'s 12px below md. */
export const TILE_RADIUS: Record<CompanyLayout, string> = {
  desktop: "rounded-lg",
  phone: "rounded-xl",
};

/**
 * A box inside a desktop card (a stage's difficulty tile, the application
 * in the head card): a tile's corners, a border and the page's background.
 */
export const INSET_SURFACE = `${TILE_RADIUS.desktop} border bg-background`;

/**
 * A score's colour against the average, the one record every surface reads:
 * `pill` a score pill or chip (its shape is the caller's, `rounded-md`),
 * `mark` a bar or a legend dot, `ring` the score ring's stroke. Above and
 * on the average are one teal, told apart by strength (the primary, and the
 * primary at 45%), so no new colour token (ADR-0022); below is amber. Colour
 * is never the only sign: the standing is also said in words.
 */
export const STANDING_TONE: Record<
  ScoreStanding,
  { pill: string; mark: string; ring: string }
> = {
  above: {
    pill: "bg-primary/15 text-accent-foreground dark:text-primary",
    mark: "bg-primary",
    ring: "text-primary",
  },
  near: {
    pill: "bg-primary/20 text-foreground",
    mark: "bg-primary/45",
    ring: "text-primary/45",
  },
  below: {
    pill: "bg-warning/15 text-warning",
    mark: "bg-warning",
    ring: "text-warning",
  },
};
