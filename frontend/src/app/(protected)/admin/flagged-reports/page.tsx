import { FlaggedReportsPage } from "./flagged-reports-page";

/** `/admin/flagged-reports` (ADR-0029, R-020): admin only, not gated. */
export default function Page() {
  return <FlaggedReportsPage />;
}
