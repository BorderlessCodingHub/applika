"use client";

import { Button } from "@/components/ui/button";

/**
 * The edit sheets' Cancel and Save (AdminTypeEdit / DeskAdminTypeEdit,
 * AdminStageEdit / DeskAdminStageEdit): the board's phone buttons below md,
 * the `Button` component in the desktop dialog. Save stays focusable while
 * pending (`aria-disabled`); the form ignores a second submit.
 */
export function FormFootButtons({
  phone,
  pending,
  action,
  onCancel,
  cancel,
  save,
}: {
  phone: boolean;
  pending: boolean;
  /** `data-action` of Save, for the E2E. */
  action: string;
  onCancel: () => void;
  cancel: string;
  save: string;
}) {
  if (phone) {
    return (
      <div className="ph-it-foot-row">
        <button
          type="button"
          onClick={onCancel}
          className="ph-btn ph-sec ph-it-cancel"
        >
          {cancel}
        </button>
        <button
          type="submit"
          aria-disabled={pending || undefined}
          data-action={action}
          className="ph-btn ph-pri ph-it-save"
        >
          {save}
        </button>
      </div>
    );
  }
  return (
    <div className="ml-auto flex gap-2">
      <Button
        type="button"
        variant="secondary"
        onClick={onCancel}
        className="h-[52px] w-[120px] rounded-2xl bg-muted px-5 text-[15px] font-semibold text-foreground hover:bg-muted/80"
      >
        {cancel}
      </Button>
      <Button
        type="submit"
        aria-disabled={pending || undefined}
        data-action={action}
        className="h-[52px] min-w-40 rounded-2xl px-5 text-[15px] font-semibold"
      >
        {save}
      </Button>
    </div>
  );
}
