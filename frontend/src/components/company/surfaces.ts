/** Which tree a company component draws for: below md, or md and up. */
export type CompanyLayout = "phone" | "desktop";

/**
 * A card on the company screens, in each tree's own pattern: the app's
 * `Card` at md and up (12px, a border, `shadow-sm`, as the dashboard's
 * cards), the phone board's `.ph-card` below md (20px, the card shadow).
 */
export const CARD_SURFACE: Record<CompanyLayout, string> = {
  desktop: "rounded-xl border bg-card text-card-foreground shadow-sm",
  phone: "rounded-[20px] bg-surface shadow-card",
};

/** A small square inside a card (initials, an icon, a rank): `.ph-tile`'s 12px below md. */
export const TILE_RADIUS: Record<CompanyLayout, string> = {
  desktop: "rounded-lg",
  phone: "rounded-xl",
};
