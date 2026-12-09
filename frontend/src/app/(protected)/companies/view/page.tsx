import { Suspense } from "react";

import { CompanyViewPage } from "./company-view-page";

/**
 * `/companies/view?id=` — a public company's page (ADR-0029). Suspense
 * for `useSearchParams` (static export).
 */
export default function Page() {
  return (
    <Suspense fallback={null}>
      <CompanyViewPage />
    </Suspense>
  );
}
