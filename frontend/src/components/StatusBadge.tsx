import type { ClaimStatus } from "../api/client";

const statusStyles: Record<ClaimStatus, string> = {
  PENDING: "border-amber-200 bg-amber-50 text-amber-800",
  AI_REVIEWED: "border-sky-200 bg-sky-50 text-sky-800",
  HUMAN_REVIEW_REQUIRED: "border-cyan-200 bg-cyan-50 text-cyan-800",
  APPROVED: "border-emerald-200 bg-emerald-50 text-emerald-800",
  DENIED: "border-rose-200 bg-rose-50 text-rose-800",
  ADJUSTED: "border-teal-200 bg-teal-50 text-teal-800",
};

type StatusBadgeProps = {
  status: ClaimStatus;
};

export function StatusBadge({ status }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex rounded-md border px-2.5 py-1 text-[11px] font-semibold tracking-[0.08em] ${statusStyles[status]}`}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}
