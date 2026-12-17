import { Suspense } from "react";

import { CompaniesPage } from "./companies-page";

/**
 * `/companies` — the company search (ADR-0032). Suspense for
 * `useSearchParams` (static export).
 */
export default function Page() {
  return (
    <Suspense fallback={null}>
      <CompaniesPage />
    </Suspense>
  );
}
