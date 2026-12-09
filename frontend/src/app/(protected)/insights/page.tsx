"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

/**
 * `/insights` is gone at every width. The owner, 2026-12-09: "move funnel
 * insigts to dashboard as a new panel and remove the page (active,
 * applications and success rate already exists in dashboard)". The Funnel
 * and the Job platforms card are on the dashboard (the Today board below
 * md); `/insights/platforms` stays. A saved link to the old path still
 * works via this client-side redirect: this is a static export, so there is
 * no server-side rewrite.
 */
export default function Page() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/dashboard");
  }, [router]);

  return null;
}
