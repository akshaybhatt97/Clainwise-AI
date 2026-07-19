import { useEffect, useState } from "react";

import { fetchFeedbackAnalytics, type FeedbackAnalytics } from "../api/client";
import { SectionCard } from "../components/SectionCard";
import { DashboardLayout } from "../components/layout/DashboardLayout";
import { navigateTo } from "../lib/router";

function MetricCard({
  label,
  value,
  helper,
}: {
  label: string;
  value: string;
  helper?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-3 text-3xl font-semibold text-slate-900">{value}</p>
      {helper ? <p className="mt-2 text-sm text-slate-600">{helper}</p> : null}
    </div>
  );
}

function DistributionTable({
  title,
  rows,
  labelKey,
  countKey,
}: {
  title: string;
  rows: Array<Record<string, string | number>>;
  labelKey: string;
  countKey: string;
}) {
  return (
    <SectionCard title={title} eyebrow="Distribution">
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200">
          <thead className="bg-slate-50 text-left text-xs uppercase tracking-[0.14em] text-slate-500">
            <tr>
              <th className="px-5 py-3">Type</th>
              <th className="px-5 py-3">Count</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 text-sm text-slate-700">
            {rows.length ? (
              rows.map((row) => (
                <tr key={`${row[labelKey]}`}>
                  <td className="px-5 py-4 font-medium text-slate-900">{String(row[labelKey])}</td>
                  <td className="px-5 py-4">{String(row[countKey])}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={2} className="px-5 py-4 text-slate-500">
                  No data available yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </SectionCard>
  );
}

export function AnalyticsPage() {
  const [analytics, setAnalytics] = useState<FeedbackAnalytics | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadAnalytics() {
      try {
        setError(null);
        const data = await fetchFeedbackAnalytics();
        setAnalytics(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to load analytics.");
      } finally {
        setIsLoading(false);
      }
    }

    void loadAnalytics();
  }, []);

  return (
    <DashboardLayout
      sidebar={
        <div className="space-y-8">
          <button
            type="button"
            onClick={() => navigateTo("/")}
            className="rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-100"
          >
            Back to Dashboard
          </button>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Analytics</p>
            <h1 className="mt-3 text-3xl font-semibold text-slate-900">
              Human-in-the-loop feedback
            </h1>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Simple feedback analytics showing how often humans override AI and which
              recommendation patterns are most common.
            </p>
          </div>
        </div>
      }
    >
      {isLoading ? (
        <SectionCard title="Loading analytics" eyebrow="Please wait">
          <p className="text-sm text-slate-600">Fetching feedback metrics from the backend...</p>
        </SectionCard>
      ) : error ? (
        <SectionCard title="Unable to load analytics" eyebrow="Error">
          <p className="text-sm text-rose-700">{error}</p>
        </SectionCard>
      ) : analytics ? (
        <div className="space-y-6">
          <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-5">
            <MetricCard label="Total Claims" value={String(analytics.total_claims)} />
            <MetricCard
              label="Human Review Required"
              value={String(analytics.human_review_required)}
            />
            <MetricCard
              label="Human Overrides"
              value={String(analytics.total_human_overrides)}
            />
            <MetricCard
              label="Override Rate"
              value={`${(analytics.override_rate * 100).toFixed(1)}%`}
            />
            <MetricCard
              label="Avg Judge Score"
              value={analytics.average_judge_score.toFixed(2)}
            />
          </section>

          <div className="grid gap-6 xl:grid-cols-3">
            <DistributionTable
              title="AI Recommendation Distribution"
              rows={analytics.count_by_recommendation_type}
              labelKey="recommendation"
              countKey="count"
            />
            <DistributionTable
              title="Final Decision Distribution"
              rows={analytics.count_by_final_decision_type}
              labelKey="final_decision"
              countKey="count"
            />
            <DistributionTable
              title="Common Reason Codes"
              rows={analytics.common_reason_codes}
              labelKey="reason_code"
              countKey="count"
            />
          </div>
        </div>
      ) : null}
    </DashboardLayout>
  );
}
