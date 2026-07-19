import type { RecommendationType } from "../api/client";

const recommendationStyles: Record<RecommendationType, string> = {
  APPROVE: "border-emerald-200 bg-emerald-50 text-emerald-800",
  DENY: "border-rose-200 bg-rose-50 text-rose-800",
  APPROVE_PARTIAL: "border-teal-200 bg-teal-50 text-teal-800",
  REQUEST_INFO: "border-amber-200 bg-amber-50 text-amber-800",
  MANUAL_REVIEW: "border-cyan-200 bg-cyan-50 text-cyan-800",
};

type RecommendationBadgeProps = {
  recommendation: RecommendationType | null;
};

export function RecommendationBadge({
  recommendation,
}: RecommendationBadgeProps) {
  if (!recommendation) {
    return <span className="text-sm text-slate-500">Not run</span>;
  }

  return (
    <span
      className={`inline-flex rounded-md border px-2.5 py-1 text-[11px] font-semibold tracking-[0.08em] ${recommendationStyles[recommendation]}`}
    >
      {recommendation.replace(/_/g, " ")}
    </span>
  );
}
