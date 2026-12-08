"use client";

import { useTranslations } from "next-intl";

/**
 * The board's red `*` after a label: looks required (R-006). A native
 * control carries `aria-required` itself, so its mark stays silent; a
 * group of buttons (stage, topics, difficulty, how, feedback, "Has it
 * happened?") has no such attribute, so its label says "(required)" to a
 * screen reader (`announce`).
 */
export function RequiredMark({ announce = false }: { announce?: boolean }) {
  const t = useTranslations("stageReport");
  return (
    <>
      <span
        aria-hidden="true"
        data-slot="required-mark"
        className="ml-0.5 text-destructive"
      >
        {"*"}
      </span>
      {announce ? <span className="sr-only"> {t("required")}</span> : null}
    </>
  );
}
