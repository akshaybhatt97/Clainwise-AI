import type { ClaimListItem } from "../api/client";
import { formatCurrency, formatDate } from "../lib/formatters";
import { RecommendationBadge } from "./RecommendationBadge";
import { StatusBadge } from "./StatusBadge";

type ClaimsTableProps = {
  claims: ClaimListItem[];
  onViewClaim: (claimId: string) => void;
};

export function ClaimsTable({ claims, onViewClaim }: ClaimsTableProps) {
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-[0.16em] text-slate-500">
            <tr>
              <th className="px-6 py-4">Claim ID</th>
              <th className="px-6 py-4">Member ID</th>
              <th className="px-6 py-4">Provider ID</th>
              <th className="px-6 py-4">Billed Amount</th>
              <th className="px-6 py-4">Date of Service</th>
              <th className="px-6 py-4">Status</th>
              <th className="px-6 py-4">AI Recommendation</th>
              <th className="px-6 py-4">Judge Score</th>
              <th className="px-6 py-4">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-sm text-slate-700">
            {claims.map((claim) => (
              <tr key={claim.claim_id} className="hover:bg-slate-50">
                <td className="px-6 py-4 font-semibold text-slate-900">{claim.claim_id}</td>
                <td className="px-6 py-4">{claim.member_id}</td>
                <td className="px-6 py-4">{claim.provider_id}</td>
                <td className="px-6 py-4">{formatCurrency(claim.billed_amount)}</td>
                <td className="px-6 py-4">{formatDate(claim.date_of_service)}</td>
                <td className="px-6 py-4">
                  <StatusBadge status={claim.status} />
                </td>
                <td className="px-6 py-4">
                  <RecommendationBadge recommendation={claim.latest_ai_recommendation} />
                </td>
                <td className="px-6 py-4">
                  {claim.latest_judge_score !== null ? claim.latest_judge_score.toFixed(2) : "N/A"}
                </td>
                <td className="px-6 py-4">
                  <button
                    type="button"
                    onClick={() => onViewClaim(claim.claim_id)}
                    className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
                  >
                    Open Review
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
