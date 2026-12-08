"use client";

import {
  InterviewTypesDesktop,
  type InterviewTypesTab,
} from "@/components/admin/interview-types/interview-types-desktop";
import { useInterviewTypesAdmin } from "@/components/admin/interview-types/use-interview-types-admin";
import { AdminInterviewTypesScreen } from "@/components/phone/screens/admin-interview-types-screen";

/**
 * `/admin/interview-types` and `/admin/interview-types/stages` (ADR-0029,
 * R-021, R-022): the managed interview types and report stage types. Admin
 * only (the admin layout's guard, and 403 ADM-1001 on every route), not
 * beta-gated (R-036). One state for both widths; below md the AdminTypes /
 * AdminStages boards, at md and up DeskAdminTypes / DeskAdminStages.
 */
export function InterviewTypesPage({ tab }: { tab: InterviewTypesTab }) {
  const admin = useInterviewTypesAdmin();
  return admin.isPhone ? (
    <AdminInterviewTypesScreen admin={admin} tab={tab} />
  ) : (
    <InterviewTypesDesktop admin={admin} tab={tab} />
  );
}
