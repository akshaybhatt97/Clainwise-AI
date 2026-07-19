import type { ResponsibilityBoundaryLayer, ResponsibilityBoundaryResponse } from "../../api/client";

type ResponsibilityBoundaryPanelProps = {
  boundary: ResponsibilityBoundaryResponse | null | undefined;
};

export function ResponsibilityBoundaryPanel({
  boundary,
}: ResponsibilityBoundaryPanelProps) {
  if (!boundary) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6">
        <p className="text-sm text-slate-600">
          No responsibility boundary summary is available for the selected run.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-cyan-100 bg-gradient-to-r from-[#e9f9ff] to-white p-5">
        <p className="text-sm font-semibold text-[#0f4c81]">AI Responsibility Boundary</p>
        <p className="mt-2 text-sm leading-6 text-slate-700">{boundary.summary}</p>
      </div>

      <div className="overflow-hidden rounded-2xl border border-sky-100 bg-white shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200">
            <thead className="bg-slate-50">
              <tr>
                {[
                  "Layer",
                  "Used for",
                  "Method",
                  "Decision authority",
                  "Used in this run",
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
              {boundary.layers.map((layer) => (
                <tr key={layer.layer} className="align-top">
                  <td className="px-4 py-4">
                    <p className="text-sm font-semibold text-slate-900">{layer.layer}</p>
                  </td>
                  <td className="px-4 py-4 text-sm leading-6 text-slate-700">{layer.used_for}</td>
                  <td className="px-4 py-4">
                    <MethodBadge method={layer.method} />
                  </td>
                  <td className="px-4 py-4 text-sm leading-6 text-slate-700">
                    {layer.decision_authority}
                  </td>
                  <td className="px-4 py-4">
                    <UsageBadge wasUsed={layer.was_used} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function MethodBadge({ method }: { method: string }) {
  const normalized = method.toLowerCase();
  let label = method;
  let classes = "border-slate-200 bg-slate-50 text-slate-700";

  if (normalized.includes("embedding") || normalized.includes("vector")) {
    label = "Embedding-based";
    classes = "border-sky-200 bg-sky-50 text-sky-800";
  } else if (normalized.includes("deterministic")) {
    label = "Deterministic";
    classes = "border-emerald-200 bg-emerald-50 text-emerald-800";
  } else if (normalized.includes("llm")) {
    label = "LLM-assisted";
    classes = "border-violet-200 bg-violet-50 text-violet-800";
  } else if (normalized.includes("human")) {
    label = "Human-controlled";
    classes = "border-amber-200 bg-amber-50 text-amber-800";
  }

  return (
    <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${classes}`}>
      {label}
    </span>
  );
}

function UsageBadge({ wasUsed }: { wasUsed: boolean }) {
  return (
    <span
      className={`rounded-full border px-3 py-1 text-xs font-semibold ${
        wasUsed
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : "border-slate-200 bg-slate-50 text-slate-600"
      }`}
    >
      {wasUsed ? "Used" : "Not used"}
    </span>
  );
}
