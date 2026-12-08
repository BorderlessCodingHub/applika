import { cn } from "@/lib/utils";

/**
 * The board's shared shapes (`Main.dc.html`: `.chip`, `.seg`, `.lbl`,
 * `.req`, `.input`), on the app's tokens, the same at both widths. A
 * control's box is 44px tall on a phone (`max-md:min-h-11`).
 */
export function chipClass(on: boolean, className?: string): string {
  return cn(
    "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3 text-sm whitespace-nowrap transition-colors disabled:cursor-not-allowed max-md:min-h-11",
    on
      ? "border-primary bg-primary-muted font-semibold text-accent-foreground"
      : "border-border-strong bg-background font-medium text-foreground",
    className,
  );
}

export const SEG_CLASS = "grid gap-1 rounded-[14px] bg-muted p-1";

export function segItemClass(on: boolean): string {
  return cn(
    "flex h-10 cursor-pointer items-center justify-center gap-1.5 rounded-[10px] border-0 px-1 text-sm disabled:cursor-not-allowed max-md:min-h-11",
    on
      ? "bg-surface font-semibold text-foreground shadow-sm"
      : "bg-transparent font-medium text-muted-foreground",
  );
}

export const LABEL_CLASS =
  "mb-1.5 block text-[13px] font-semibold text-foreground";

export const INPUT_CLASS =
  "w-full rounded-[14px] border border-border-strong bg-background px-3.5 text-base text-foreground placeholder:text-muted-foreground focus-visible:outline-2 focus-visible:outline-primary";
