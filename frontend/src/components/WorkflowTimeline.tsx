import type { WorkflowTraceEntry } from "../api/client";
import { formatDateTime } from "../lib/formatters";

const workflowLabels = [
  { key: "Claim Intake Agent", label: "claim_intake" },
  { key: "Eligibility Agent", label: "eligibility" },
  { key: "Provider Network Agent", label: "provider_network" },
  { key: "Policy Retrieval Agent", label: "policy_retrieval" },
  { key: "Rule Check Agent", label: "rule_check" },
  { key: "Adjudication Agent", label: "adjudication" },
  { key: "Readiness Scoring Agent", label: "readiness_scoring" },
  { key: "Judge Agent", label: "judge" },
  { key: "Human Review Router", label: "human_review_router" },
  { key: "Human Review Interrupt", label: "human_review_interrupt" },
  { key: "Audit Logger", label: "audit_logger" },
] as const;

type WorkflowTimelineProps = {
  workflowTrace: WorkflowTraceEntry[];
};

function getStatusClasses(status: string) {
  if (status === "completed") {
    return "border-emerald-200 bg-emerald-50 text-emerald-800";
  }
  if (status === "failed") {
    return "border-rose-200 bg-rose-50 text-rose-800";
  }
  return "border-sky-100 bg-sky-50 text-slate-700";
}

export function WorkflowTimeline({ workflowTrace }: WorkflowTimelineProps) {
  const traceMap = new Map(workflowTrace.map((entry) => [entry.node, entry]));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-[0.14em] text-slate-500">
        {workflowLabels.map((step, index) => (
          <div key={step.key} className="flex items-center gap-2">
            <span>{step.label}</span>
            {index < workflowLabels.length - 1 ? <span className="text-teal-500">→</span> : null}
          </div>
        ))}
      </div>
      <div className="space-y-3">
        {workflowLabels.map((step, index) => {
          const trace = traceMap.get(step.key);
          const status = trace?.status ?? "skipped";
          return (
            <details
              key={step.key}
              className="group overflow-hidden rounded-xl border border-sky-100 bg-white shadow-[0_8px_20px_rgba(18,52,79,0.06)]"
              open={index === 0}
            >
              <summary className="flex cursor-pointer list-none items-start justify-between gap-4 bg-gradient-to-r from-slate-50 to-sky-50/70 p-5">
                <div className="flex items-start gap-4">
                  <div className="mt-1 flex h-9 w-9 items-center justify-center rounded-full border border-teal-200 bg-teal-50 text-sm font-semibold text-teal-800">
                    {index + 1}
                  </div>
                  <div>
                    <p className="font-semibold text-slate-900">{step.label}</p>
                    <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
                      {trace?.summary ?? "This node did not execute in the latest visible trace."}
                    </p>
                  </div>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <span
                    className={`rounded-md border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-[0.08em] ${getStatusClasses(
                      status,
                    )}`}
                  >
                    {status}
                  </span>
                  <span className="text-xs text-slate-500">
                    {trace?.timestamp ? formatDateTime(trace.timestamp) : "No timestamp"}
                  </span>
                </div>
              </summary>
              <div className="border-t border-sky-100 bg-white p-5">
                <div className="rounded-xl border border-slate-200 bg-[#0f2336] shadow-inner">
                  <div className="flex items-center justify-between border-b border-white/10 bg-[#14304a] px-4 py-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-cyan-200">
                        Workflow JSON
                      </p>
                      <p className="mt-1 text-xs text-slate-300">
                        Structured node output for audit and review.
                      </p>
                    </div>
                    <span className="rounded-full border border-cyan-400/20 bg-cyan-400/10 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-cyan-100">
                      {status}
                    </span>
                  </div>
                  <pre className="overflow-x-auto whitespace-pre-wrap px-4 py-4 text-xs leading-6 text-slate-100">
                    {JSON.stringify(trace?.details ?? { status: "skipped" }, null, 2)}
                  </pre>
                </div>
              </div>
            </details>
          );
        })}
      </div>
    </div>
  );
}
