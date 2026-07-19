import { Fragment, useMemo, useState } from "react";

import type { RetrievalTraceCandidate, RetrievalTraceResponse } from "../../api/client";

type BedrockRetrievalTracePanelProps = {
  trace: RetrievalTraceResponse | null;
  isLoading?: boolean;
  error?: string | null;
};

export function BedrockRetrievalTracePanel({
  trace,
  isLoading = false,
  error = null,
}: BedrockRetrievalTracePanelProps) {
  const [expandedRowId, setExpandedRowId] = useState<number | null>(null);

  const maskedKnowledgeBaseId = useMemo(() => {
    if (!trace?.knowledge_base_id) {
      return "Not applicable";
    }
    const value = trace.knowledge_base_id;
    if (value.length <= 8) {
      return value;
    }
    return `${value.slice(0, 4)}...${value.slice(-4)}`;
  }, [trace?.knowledge_base_id]);

  if (isLoading) {
    return (
      <div className="rounded-2xl border border-sky-100 bg-white p-6">
        <p className="text-sm text-slate-600">Loading retrieval trace...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6">
        <p className="text-sm font-medium text-rose-800">Unable to load retrieval trace.</p>
        <p className="mt-2 text-sm text-rose-700">{error}</p>
      </div>
    );
  }

  if (!trace) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6">
        <p className="text-sm text-slate-600">
          No retrieval trace is available for the selected run.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-cyan-100 bg-gradient-to-r from-[#f2fbff] to-white p-5">
        <p className="text-sm font-semibold text-[#0f4c81]">Retrieval Governance Note</p>
        <p className="mt-2 text-sm leading-6 text-slate-700">
          Evidence relevance is scored deterministically. The LLM does not decide document relevance.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <SummaryCard label="Retrieval Method" value={formatMethod(trace.retrieval_method)} />
        <SummaryCard label="Knowledge Base" value={maskedKnowledgeBaseId} />
        <SummaryCard label="Top K" value={String(trace.top_k)} />
        <SummaryCard label="Fallback Used" value={trace.fallback_used ? "Yes" : "No"} />
        <SummaryCard label="Retrieved Count" value={String(trace.retrieved_count)} />
        <SummaryCard label="Selected Count" value={String(trace.selected_count)} />
        <SummaryCard label="Strong / Moderate" value={`${trace.strong_count} / ${trace.moderate_count}`} />
        <SummaryCard label="Weak / Rejected" value={`${trace.weak_count} / ${trace.rejected_count}`} />
      </div>

      <div className="rounded-2xl border border-sky-100 bg-white p-5 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
        <p className="text-sm font-semibold text-slate-900">Generated Query</p>
        <p className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-4 text-sm leading-6 text-slate-700">
          {trace.query_text || "No retrieval query was captured."}
        </p>
        {trace.error_message ? (
          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            {trace.error_message}
          </div>
        ) : null}
      </div>

      <div className="overflow-hidden rounded-2xl border border-sky-100 bg-white shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
        <div className="border-b border-slate-200 px-5 py-4">
          <h3 className="text-lg font-semibold text-slate-900">Retrieved Evidence Candidates</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50">
              <tr>
                {[
                  "Source Title",
                  "Section",
                  "Bedrock Score",
                  "Final Relevance",
                  "Evidence Strength",
                  "Selected?",
                  "Rejection Reason",
                ].map((heading) => (
                  <th
                    key={heading}
                    className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-[0.12em] text-slate-500"
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {trace.candidates.length ? (
                trace.candidates.map((candidate) => (
                  <Fragment key={candidate.id}>
                    <tr
                      className="cursor-pointer transition hover:bg-sky-50/50"
                      onClick={() =>
                        setExpandedRowId((current) => (current === candidate.id ? null : candidate.id))
                      }
                    >
                      <td className="px-4 py-4 text-sm font-medium text-slate-900">{candidate.source_title}</td>
                      <td className="px-4 py-4 text-sm text-slate-600">{candidate.source_section}</td>
                      <td className="px-4 py-4 text-sm text-slate-600">{formatScore(candidate.bedrock_score)}</td>
                      <td className="px-4 py-4 text-sm text-slate-900">{candidate.final_relevance_score}</td>
                      <td className="px-4 py-4 text-sm">
                        <StrengthBadge strength={candidate.evidence_strength} />
                      </td>
                      <td className="px-4 py-4 text-sm text-slate-600">
                        {candidate.selected_for_decision ? "Yes" : "No"}
                      </td>
                      <td className="px-4 py-4 text-sm text-slate-600">{candidate.rejection_reason ?? "N/A"}</td>
                    </tr>
                    {expandedRowId === candidate.id ? (
                      <tr key={`${candidate.id}-expanded`} className="bg-slate-50/80">
                        <td colSpan={7} className="px-4 py-5">
                          <ExpandedCandidate candidate={candidate} />
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">
                    No candidate records were captured for this retrieval trace.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function SummaryCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-sky-100 bg-white p-4 shadow-[0_6px_16px_rgba(18,52,79,0.05)]">
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">{label}</p>
      <p className="mt-3 text-sm font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function StrengthBadge({ strength }: { strength: string }) {
  const styles: Record<string, string> = {
    STRONG: "border-emerald-200 bg-emerald-50 text-emerald-800",
    MODERATE: "border-sky-200 bg-sky-50 text-sky-800",
    WEAK: "border-amber-200 bg-amber-50 text-amber-800",
    REJECTED: "border-rose-200 bg-rose-50 text-rose-800",
  };

  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${styles[strength] ?? "border-slate-200 bg-slate-50 text-slate-700"}`}>
      {strength}
    </span>
  );
}

function ExpandedCandidate({ candidate }: { candidate: RetrievalTraceCandidate }) {
  return (
    <div className="grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
      <div className="space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Excerpt</p>
          <p className="mt-2 text-sm leading-6 text-slate-700">{candidate.excerpt}</p>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Metadata</p>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-xl bg-[#10263b] px-4 py-4 text-xs leading-6 text-slate-100">
            {JSON.stringify(candidate.metadata_json ?? {}, null, 2)}
          </pre>
        </div>
      </div>
      <div className="space-y-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Score Breakdown</p>
          <div className="mt-2 rounded-xl border border-slate-200 bg-white">
            <BreakdownRow label="Bedrock vector score" value={candidate.bedrock_vector_score} />
            <BreakdownRow label="Code match score" value={candidate.code_match_score} />
            <BreakdownRow label="Metadata match score" value={candidate.metadata_match_score} />
            <BreakdownRow label="Policy version score" value={candidate.policy_version_score} />
            <BreakdownRow label="Source authority score" value={candidate.source_authority_score} />
          </div>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">Location</p>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap rounded-xl bg-[#10263b] px-4 py-4 text-xs leading-6 text-slate-100">
            {JSON.stringify(candidate.location_json ?? {}, null, 2)}
          </pre>
        </div>
      </div>
    </div>
  );
}

function BreakdownRow({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-slate-100 px-4 py-3 last:border-b-0">
      <span className="text-sm text-slate-600">{label}</span>
      <span className="text-sm font-semibold text-slate-900">{value}</span>
    </div>
  );
}

function formatMethod(value: string): string {
  return value
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function formatScore(value: number | null): string {
  if (value === null || value === undefined) {
    return "N/A";
  }
  return value.toFixed(2);
}
