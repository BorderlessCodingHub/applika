"use client";
import { motion } from "framer-motion";
import {
  Users,
  Activity,
  FileText,
  Trophy,
  XCircle,
  TrendingUp,
  BarChart3,
  UserPlus,
  CheckCircle2,
  CalendarDays,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useAdminStats } from "@/hooks/use-admin";
import { Skeleton } from "@/components/ui/skeleton";
import { AnimatedCounter } from "./animated-counter";
import type { LucideIcon } from "lucide-react";
import { AdminPlatformStats } from "@/services/types/admin";

type StatKey =
  | "total_users"
  | "active_30d"
  | "new_7d"
  | "total_apps"
  | "avg_apps"
  | "offers"
  | "denials"
  | "conversion_rate"
  | "finalization_rate"
  | "apps_30d";

interface StatDef {
  key: StatKey;
  icon: LucideIcon;
  accent: string;
  glowColor: string;
  getValue: (d: AdminPlatformStats | undefined) => number;
  suffix?: string;
  decimals?: number;
}

const STATS: StatDef[] = [
  {
    key: "total_users",
    icon: Users,
    accent: "text-amber-400",
    glowColor: "rgba(251, 191, 36, 0.12)",
    getValue: (d) => {
      return d ? d.total_users : 0;
    },
  },
  {
    key: "active_30d",
    icon: Activity,
    accent: "text-emerald-400",
    glowColor: "rgba(52, 211, 153, 0.12)",
    getValue: (d) => {
      return d ? d.active_users_30d : 0;
    },
  },
  {
    key: "new_7d",
    icon: UserPlus,
    accent: "text-sky-400",
    glowColor: "rgba(56, 189, 248, 0.12)",
    getValue: (d) => {
      return d ? d.new_users_7d : 0;
    },
  },
  {
    key: "total_apps",
    icon: FileText,
    accent: "text-violet-400",
    glowColor: "rgba(167, 139, 250, 0.12)",
    getValue: (d) => {
      return d ? d.total_applications : 0;
    },
  },
  {
    key: "avg_apps",
    icon: BarChart3,
    accent: "text-orange-400",
    glowColor: "rgba(251, 146, 60, 0.12)",
    getValue: (d) => {
      return d ? d.avg_applications_per_user : 0;
    },
    decimals: 1,
  },
  {
    key: "offers",
    icon: Trophy,
    accent: "text-primary",
    glowColor: "color-mix(in oklab, var(--primary) 12%, transparent)",
    getValue: (d) => {
      return d ? d.total_offers : 0;
    },
  },
  {
    key: "denials",
    icon: XCircle,
    accent: "text-rose-400",
    glowColor: "rgba(251, 113, 133, 0.12)",
    getValue: (d) => {
      return d ? d.total_denials : 0;
    },
  },
  {
    key: "conversion_rate",
    icon: TrendingUp,
    accent: "text-emerald-400",
    glowColor: "rgba(52, 211, 153, 0.12)",
    getValue: (d) => {
      return d ? d.global_conversion_rate : 0;
    },
    suffix: "%",
    decimals: 1,
  },
  {
    key: "finalization_rate",
    icon: CheckCircle2,
    accent: "text-cyan-400",
    glowColor: "rgba(34, 211, 238, 0.12)",
    getValue: (d) => {
      return d ? d.finalization_rate : 0;
    },
    suffix: "%",
    decimals: 1,
  },
  {
    key: "apps_30d",
    icon: CalendarDays,
    accent: "text-pink-400",
    glowColor: "rgba(244, 114, 182, 0.12)",
    getValue: (d) => {
      return d ? d.applications_last_30d : 0;
    },
  },
];

export function AdminStatCards() {
  const { data, isLoading } = useAdminStats();
  const t = useTranslations("admin.dashboard.stats");

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 xl:grid-cols-5">
      {STATS.map((stat, i) => (
        <motion.div
          key={stat.key}
          initial={{ opacity: 0, y: 16, scale: 0.96 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{
            duration: 0.5,
            delay: i * 0.06,
            ease: [0.22, 1, 0.36, 1],
          }}
          className="group relative admin-card overflow-hidden rounded-xl border border-border/60 bg-card p-4 transition-all duration-300 hover:border-border hover:shadow-elevated"
        >
          {/* Subtle glow on hover */}
          <div
            className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-500 group-hover:opacity-100"
            style={{
              background: `radial-gradient(ellipse at 50% 0%, ${stat.glowColor}, transparent 70%)`,
            }}
          />

          <div className="relative z-10">
            <div className="mb-3 flex items-start justify-between gap-2">
              <span className="min-w-0 font-display text-[11px] leading-snug font-medium tracking-wide-label text-muted-foreground uppercase">
                {t(stat.key)}
              </span>
              <stat.icon
                className={`hidden h-4 w-4 shrink-0 sm:block ${stat.accent} opacity-70`}
              />
            </div>

            {isLoading ? (
              <Skeleton className="h-8 w-20" />
            ) : (
              <AnimatedCounter
                value={stat.getValue(data)}
                decimals={stat.decimals ?? 0}
                suffix={stat.suffix ?? ""}
                className={`font-numeric text-2xl font-bold tracking-tight ${stat.accent}`}
              />
            )}
          </div>
        </motion.div>
      ))}
    </div>
  );
}
