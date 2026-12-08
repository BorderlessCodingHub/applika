/** The board's red `*` after a label: looks required (R-006); the control
 * itself carries `aria-required`. */
export function RequiredMark() {
  return (
    <span aria-hidden="true" className="ml-0.5 text-destructive">
      {"*"}
    </span>
  );
}
