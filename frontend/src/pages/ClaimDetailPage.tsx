import { useEffect, useMemo, useState } from "react";

import {
  fetchClaimDetail,
  fetchClaimRunDetail,
  fetchClaimRunRetrievalTrace,
  fetchClaimRuns,
  fetchClaimRunState,
  fetchPolicyDocuments,
  resumeClaimHumanReview,
  runClaimAdjudication,
  type ClaimDetailResponse,
  type HumanReview,
  type HumanReviewResumePayload,
  type LangGraphRunDetail,
  type LangGraphRunStartResponse,
  type LangGraphRunState,
  type LangGraphRunSummary,
  type PolicyDocument,
  type RetrievalTraceResponse,
  type WorkflowTraceEntry,
} from "../api/client";
import { HumanReviewForm } from "../components/HumanReviewForm";
import { MetricRow } from "../components/MetricRow";
import { RecommendationBadge } from "../components/RecommendationBadge";
import { SectionCard } from "../components/SectionCard";
import { StatusBadge } from "../components/StatusBadge";
import { WorkflowTimeline } from "../components/WorkflowTimeline";
import { ResponsibilityBoundaryPanel } from "../components/ai/ResponsibilityBoundaryPanel";
import { DashboardLayout } from "../components/layout/DashboardLayout";
import { BedrockRetrievalTracePanel } from "../components/retrieval/BedrockRetrievalTracePanel";
import { formatCurrency, formatDate, formatDateTime } from "../lib/formatters";
import { navigateTo } from "../lib/router";

type ClaimDetailPageProps = {
  claimId: string;
};

type ClaimDetailTab =
  | "overview"
  | "workflow_graph"
  | "retrieval_trace"
  | "score_breakdown"
  | "evidence_lineage"
  | "ai_boundaries"
  | "audit_trail"
  | "raw_state";

type WorkflowGraphStep = {
  label: string;
  status: string;
  summary: string;
};

const TAB_OPTIONS: Array<{ id: ClaimDetailTab; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "workflow_graph", label: "Workflow Graph" },
  { id: "retrieval_trace", label: "Retrieval Trace" },
  { id: "score_breakdown", label: "Score Breakdown" },
  { id: "evidence_lineage", label: "Evidence Lineage" },
  { id: "ai_boundaries", label: "AI Boundaries" },
  { id: "audit_trail", label: "Audit Trail" },
  { id: "raw_state", label: "Raw State" },
];

export function ClaimDetailPage({ claimId }: ClaimDetailPageProps) {
  const [claimDetail, setClaimDetail] = useState<ClaimDetailResponse | null>(null);
  const [policyDocuments, setPolicyDocuments] = useState<PolicyDocument[]>([]);
  const [runs, setRuns] = useState<LangGraphRunSummary[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [activeRunDetail, setActiveRunDetail] = useState<LangGraphRunDetail | null>(null);
  const [activeRawState, setActiveRawState] = useState<LangGraphRunState | null>(null);
  const [activeRetrievalTrace, setActiveRetrievalTrace] = useState<RetrievalTraceResponse | null>(null);
  const [activeTab, setActiveTab] = useState<ClaimDetailTab>("overview");
  const [lastRunResponse, setLastRunResponse] = useState<LangGraphRunStartResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);
  const [isLoadingRetrievalTrace, setIsLoadingRetrievalTrace] = useState(false);
  const [resumeMessage, setResumeMessage] = useState<string | null>(null);
  const [retrievalTraceError, setRetrievalTraceError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadPage() {
      try {
        setError(null);
        const [detail, documents, runList] = await Promise.all([
          fetchClaimDetail(claimId),
          fetchPolicyDocuments(),
          fetchClaimRuns(claimId),
        ]);
        setClaimDetail(detail);
        setPolicyDocuments(documents);
        setRuns(runList);

        if (runList.length > 0) {
          const nextRunId = runList[0].run_id;
          setActiveRunId(nextRunId);
          await loadRunArtifacts(nextRunId);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to load claim detail.");
      } finally {
        setIsLoading(false);
      }
    }

    void loadPage();
  }, [claimId]);

  async function loadRunArtifacts(runId: string) {
    const [runDetail, runState, retrievalTrace] = await Promise.all([
      fetchClaimRunDetail(claimId, runId),
      fetchClaimRunState(claimId, runId).catch(() => null),
      fetchClaimRunRetrievalTrace(claimId, runId).catch(() => null),
    ]);
    setActiveRunDetail(runDetail);
    setActiveRawState(runState);
    setActiveRetrievalTrace(retrievalTrace);
    setRetrievalTraceError(null);
  }

  async function refreshClaimData(targetRunId?: string | null) {
    const [detail, runList] = await Promise.all([
      fetchClaimDetail(claimId),
      fetchClaimRuns(claimId),
    ]);

    setClaimDetail(detail);
    setRuns(runList);

    const nextRunId = targetRunId ?? runList[0]?.run_id ?? null;
    setActiveRunId(nextRunId);
    if (nextRunId) {
      await loadRunArtifacts(nextRunId);
    } else {
      setActiveRunDetail(null);
      setActiveRawState(null);
      setActiveRetrievalTrace(null);
    }
  }

  async function handleRunAdjudication() {
    try {
      setIsRunning(true);
      setResumeMessage(null);
      setError(null);
      const result = await runClaimAdjudication(claimId);
      setLastRunResponse(result);
      await refreshClaimData(result.run_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to run adjudication.");
    } finally {
      setIsRunning(false);
    }
  }

  async function handleSubmitHumanReview(payload: HumanReviewResumePayload) {
    if (!activeRunId) {
      setError("Select a LangGraph run before submitting human review.");
      return;
    }

    try {
      setIsSubmittingReview(true);
      setError(null);
      const result = await resumeClaimHumanReview(claimId, activeRunId, payload);
      setLastRunResponse(result);
      setResumeMessage("Graph resumed and completed after reviewer input.");
      await refreshClaimData(activeRunId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to resume human review.");
    } finally {
      setIsSubmittingReview(false);
    }
  }

  async function handleSelectRun(runId: string) {
    try {
      setActiveRunId(runId);
      setError(null);
      await loadRunArtifacts(runId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load selected run.");
    }
  }

  async function handleSelectTab(tab: ClaimDetailTab) {
    setActiveTab(tab);
    if (tab !== "retrieval_trace" || !activeRunId || activeRetrievalTrace || isLoadingRetrievalTrace) {
      return;
    }
    try {
      setIsLoadingRetrievalTrace(true);
      setRetrievalTraceError(null);
      const trace = await fetchClaimRunRetrievalTrace(claimId, activeRunId);
      setActiveRetrievalTrace(trace);
    } catch (err) {
      setRetrievalTraceError(
        err instanceof Error ? err.message : "Unable to load retrieval trace.",
      );
    } finally {
      setIsLoadingRetrievalTrace(false);
    }
  }

  const detail = claimDetail;
  const activeRun = activeRunDetail;
  const runStatus = lastRunResponse?.status ?? activeRun?.status ?? null;

  const activeRecommendation = lastRunResponse?.recommendation ?? null;
  const activeReadinessScore = lastRunResponse?.readiness_score ?? activeRun?.readiness_score ?? null;
  const activeJudgeEvaluation = lastRunResponse?.judge_evaluation ?? activeRun?.judge_evaluation ?? null;
  const activeRoutingDecision =
    lastRunResponse?.routing_decision ??
    ((activeRun?.state_summary?.routing_decision as Record<string, unknown> | undefined) ?? null);
  const activeHumanReview =
    ((activeRun?.human_review as Partial<HumanReview> | null) ?? detail?.human_review ?? null);
  const reviewerDecisionPending = Boolean(activeRunId) && !activeHumanReview;
  const activeRoutingReasons =
    ((activeRoutingDecision?.routing_reasons as string[] | undefined) ??
      (activeRoutingDecision?.reasons as string[] | undefined) ??
      []);

  const evidenceCards = useMemo(() => {
    if (activeRecommendation?.evidence_used) {
      return activeRecommendation.evidence_used;
    }
    return policyDocuments.map((document) => ({
      source_title: document.title,
      source_section: document.document_type,
      excerpt: document.content,
      relevance_score: 0.5,
    }));
  }, [activeRecommendation, policyDocuments]);

  const workflowGraphSteps = useMemo(
    () =>
      buildWorkflowGraphSteps({
        workflowTrace: activeRun?.workflow_trace ?? [],
        retrievalTrace: activeRetrievalTrace,
      }),
    [activeRun?.workflow_trace, activeRetrievalTrace],
  );

  const activeAuditLogs = activeRun?.audit_logs ?? [];
  const activeRawGraphState = activeRawState?.state ?? null;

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
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">Claim Detail</p>
            <h1 className="mt-3 text-3xl font-semibold text-slate-900">{claimId}</h1>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              This reviewer workspace consolidates claim findings, policy support, pricing checks, and final decision controls in one enterprise review packet.
            </p>
          </div>
          {detail?.claim ? (
            <div className="rounded-2xl border border-sky-200 bg-gradient-to-br from-[#0f4c81] to-[#1f7a8c] p-5 text-white shadow-[0_16px_32px_rgba(15,76,129,0.18)]">
              <p className="text-sm text-sky-50/85">Current status</p>
              <div className="mt-3">
                <StatusBadge status={detail.claim.status} />
              </div>
              <p className="mt-4 text-sm text-sky-50/90">
                Supporting evidence, pricing checks, and review findings are assembled here for reviewer action. Final claim disposition is recorded only after human review.
              </p>
            </div>
          ) : null}
          <div className="rounded-2xl border border-cyan-100 bg-gradient-to-br from-[#ecfbfb] to-white p-5 shadow-[0_8px_20px_rgba(18,52,79,0.06)]">
            <p className="text-sm font-medium text-[#0f4c81]">Review History</p>
            <p className="mt-2 text-sm text-slate-700">
              Select a prior review run to inspect the reviewer packet, workflow controls, supporting evidence, and recorded final outcome.
            </p>
            {runs.length ? (
              <div className="mt-4 space-y-3">
                {runs.map((run) => (
                  <button
                    key={run.run_id}
                    type="button"
                    onClick={() => void handleSelectRun(run.run_id)}
                    className={`w-full rounded-xl border px-4 py-3 text-left transition ${
                      activeRunId === run.run_id
                        ? "border-[#0f4c81] bg-sky-50 shadow-[0_8px_18px_rgba(15,76,129,0.1)]"
                        : "border-slate-200 bg-white hover:border-sky-300"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-sm font-semibold text-slate-900">{run.run_id.slice(0, 8)}</span>
                      <span className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-700">
                        {run.status}
                      </span>
                    </div>
                    <p className="mt-2 text-xs text-slate-500">{formatDateTime(run.started_at)}</p>
                    <p className="mt-2 text-sm text-slate-700">
                      Recommendation: {run.recommendation ?? "Pending"} | Judge: {run.judge_score ?? "N/A"}
                    </p>
                  </button>
                ))}
              </div>
            ) : (
              <p className="mt-4 text-sm text-slate-500">No prior review activity has been recorded for this claim yet.</p>
            )}
          </div>
        </div>
      }
    >
      {isLoading ? (
        <SectionCard title="Loading claim" eyebrow="Please wait">
          <p className="text-sm text-slate-600">Fetching claim detail and LangGraph run history from the backend API...</p>
        </SectionCard>
      ) : error ? (
        <SectionCard title="Unable to load claim" eyebrow="Error">
          <p className="text-sm text-rose-700">{error}</p>
        </SectionCard>
      ) : detail ? (
        <div className="space-y-6">
          {reviewerDecisionPending ? (
            <SectionCard title="Human Decision Required" eyebrow="Reviewer Action">
              <div className="rounded-2xl border border-amber-200 bg-gradient-to-r from-amber-50 to-orange-50 p-5">
                <p className="text-sm font-semibold text-amber-900">
                  This claim is ready for final reviewer disposition.
                </p>
                <p className="mt-2 text-sm leading-6 text-amber-800">
                  Review the recommendation, policy support, scoring output, and routing rationale below before recording the final adjudication outcome.
                </p>
              </div>
            </SectionCard>
          ) : null}

          {resumeMessage ? (
            <SectionCard title="Human Decision Recorded" eyebrow="Review Complete">
              <p className="text-sm text-emerald-700">{resumeMessage}</p>
            </SectionCard>
          ) : null}

          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
            <SectionCard
              title="Claim Summary"
              eyebrow="Core Claim Data"
              action={
                <button
                  type="button"
                  onClick={handleRunAdjudication}
                  disabled={isRunning}
                  className="rounded-md bg-slate-900 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {isRunning ? "Running..." : "Generate Review Packet"}
                </button>
              }
            >
              <div className="grid gap-6 md:grid-cols-2">
                <div className="rounded-2xl border border-sky-100 bg-gradient-to-br from-white to-sky-50/80 p-5">
                  <MetricRow label="Claim ID" value={detail.claim.claim_id} />
                  <MetricRow label="Member ID" value={detail.claim.member_id} />
                  <MetricRow label="Provider ID" value={detail.claim.provider_id} />
                  <MetricRow label="Procedure Code" value={detail.claim.procedure_code} />
                  <MetricRow label="Diagnosis Code" value={detail.claim.diagnosis_code || "Missing"} />
                </div>
                <div className="rounded-2xl border border-teal-100 bg-gradient-to-br from-white to-teal-50/70 p-5">
                  <MetricRow label="Billed Amount" value={formatCurrency(detail.claim.billed_amount)} />
                  <MetricRow label="Date of Service" value={formatDate(detail.claim.date_of_service)} />
                  <MetricRow label="Place of Service" value={detail.claim.place_of_service} />
                  <MetricRow label="Prior Auth Required" value={detail.claim.prior_auth_required ? "Yes" : "No"} />
                  <div className="flex items-center justify-between gap-4 py-3">
                    <span className="text-sm text-slate-500">Status</span>
                    <StatusBadge status={detail.claim.status} />
                  </div>
                </div>
              </div>
            </SectionCard>

            <SectionCard title="Reviewer Work Packet" eyebrow="Run Lifecycle">
              <div className="space-y-4">
                <MetricRow label="Run ID" value={activeRunId ?? "No run selected"} />
                <MetricRow label="Run Status" value={runStatus ?? "Not started"} />
                <MetricRow label="Thread ID" value={activeRun?.thread_id ?? lastRunResponse?.thread_id ?? "N/A"} />
                <MetricRow label="Review Route" value={String(activeRoutingDecision?.route ?? "Pending")} />
                <MetricRow
                  label="Final Human Decision Pending"
                  value={reviewerDecisionPending ? "Yes" : "No"}
                />
              </div>
            </SectionCard>
          </div>

          <SectionCard title="Agentic Review Banner" eyebrow="Bedrock + AgentCore Demo">
            <div className="rounded-2xl border border-cyan-100 bg-gradient-to-r from-[#edf9ff] via-white to-[#f0fbfb] p-5">
              <p className="text-sm font-semibold text-[#0f4c81]">
                LangGraph controls the workflow. Bedrock retrieves and explains. Deterministic services score and route. Human reviewer decides.
              </p>
              <p className="mt-2 text-sm leading-6 text-slate-700">
                Use the tabs below to move from executive summary to workflow control flow, retrieval traceability, scoring transparency, and raw state inspection for interview-style demos.
              </p>
            </div>
          </SectionCard>

          <div className="grid gap-6 xl:grid-cols-[1fr_1fr]">
            <SectionCard title="AI Review Summary" eyebrow="Decision Support">
              <div className="space-y-4">
                <div>
                  <p className="text-sm text-slate-500">Suggested Review Option</p>
                  <div className="mt-2">
                    <RecommendationBadge
                      recommendation={
                        activeRecommendation?.recommendation ??
                        detail.latest_agent_decision?.recommendation ??
                        null
                      }
                    />
                  </div>
                </div>
                <MetricRow
                  label="Approved Amount"
                  value={formatCurrency(activeRecommendation?.approved_amount)}
                />
                <MetricRow
                  label="Denied Amount"
                  value={formatCurrency(activeRecommendation?.denied_amount)}
                />
                <MetricRow label="Reason Code" value={activeRecommendation?.reason_code ?? "N/A"} />
                <div className="rounded-2xl border border-sky-100 bg-gradient-to-br from-white to-sky-50/70 p-4">
                  <p className="text-sm text-[#155b93]">Reviewer Guidance</p>
                  <p className="mt-2 text-sm leading-6 text-slate-700">
                    {activeRecommendation?.explanation ??
                      detail.latest_agent_decision?.explanation ??
                      "No review summary has been generated yet."}
                  </p>
                </div>
                {activeJudgeEvaluation?.judge_summary ? (
                  <div className="rounded-2xl border border-teal-100 bg-gradient-to-br from-white to-teal-50/70 p-4">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm text-[#155b93]">Judge Summary</p>
                      <span className="rounded-full border border-sky-200 bg-white px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-sky-800">
                        {activeJudgeEvaluation.summary_source === "BEDROCK_LLM"
                          ? "Bedrock Summary"
                          : "Deterministic Template"}
                      </span>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-slate-700">
                      {activeJudgeEvaluation.judge_summary}
                    </p>
                  </div>
                ) : null}
              </div>
            </SectionCard>

            <SectionCard title="Readiness & Judge" eyebrow="Transparent Scoring">
              <div className="space-y-4">
                <MetricRow
                  label="Readiness Score"
                  value={activeReadinessScore ? String(activeReadinessScore.total_score) : "N/A"}
                />
                <MetricRow
                  label="Risk Level"
                  value={activeReadinessScore?.risk_level ?? "N/A"}
                />
                <MetricRow
                  label="Decision Confidence"
                  value={activeReadinessScore ? String(activeReadinessScore.decision_confidence) : "N/A"}
                />
                <MetricRow
                  label="Judge Verdict"
                  value={activeJudgeEvaluation?.verdict ?? detail.latest_judge_evaluation?.verdict ?? "N/A"}
                />
                <MetricRow
                  label="Judge Score"
                  value={
                    activeJudgeEvaluation?.judge_score !== undefined
                      ? String(activeJudgeEvaluation.judge_score)
                      : detail.latest_judge_evaluation?.score?.toFixed(2) ?? "N/A"
                  }
                />
              </div>
            </SectionCard>
          </div>

          <SectionCard title="Run Packet Views" eyebrow="Claim Evidence Workspace">
            <div className="mb-6 flex flex-wrap gap-3 border-b border-slate-200 pb-4">
              {TAB_OPTIONS.map((tab) => (
                <TabButton
                  key={tab.id}
                  label={tab.label}
                  isActive={activeTab === tab.id}
                  onClick={() => void handleSelectTab(tab.id)}
                />
              ))}
            </div>

            {activeTab === "overview" ? (
              <div className="space-y-6">
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
                  <SummaryMetricCard
                    label="Recommendation"
                    value={activeRecommendation?.recommendation ?? "Pending"}
                  />
                  <SummaryMetricCard
                    label="Readiness Score"
                    value={activeReadinessScore ? String(activeReadinessScore.total_score) : "N/A"}
                  />
                  <SummaryMetricCard
                    label="Judge Score"
                    value={
                      activeJudgeEvaluation?.judge_score !== undefined
                        ? String(activeJudgeEvaluation.judge_score)
                        : "N/A"
                    }
                  />
                  <SummaryMetricCard
                    label="Human Review Required"
                    value={
                      reviewerDecisionPending ||
                      activeReadinessScore?.requires_human_review ||
                      activeJudgeEvaluation?.requires_human_review ||
                      activeRoutingDecision?.requires_human_review
                        ? "Yes"
                        : "No"
                    }
                  />
                  <SummaryMetricCard label="Run Status" value={runStatus ?? "Not started"} />
                </div>
                <div className="grid gap-6 xl:grid-cols-[1fr_0.9fr]">
                  <div className="rounded-2xl border border-sky-100 bg-gradient-to-br from-white to-sky-50/70 p-5 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
                    <p className="text-sm font-semibold text-[#0f4c81]">Routing Reasons</p>
                    {activeRoutingReasons.length ? (
                      <div className="mt-4 flex flex-wrap gap-2">
                        {activeRoutingReasons.map((reason) => (
                          <span
                            key={reason}
                            className="rounded-full border border-sky-200 bg-white px-3 py-1 text-xs font-semibold text-sky-800"
                          >
                            {reason}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-3 text-sm text-slate-600">
                        No routing reasons have been recorded for this run yet.
                      </p>
                    )}
                  </div>
                  <div className="rounded-2xl border border-teal-100 bg-gradient-to-br from-white to-teal-50/70 p-5 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
                    <p className="text-sm font-semibold text-[#0f4c81]">Support Summary</p>
                    <p className="mt-3 text-sm leading-6 text-slate-700">
                      {activeRecommendation?.explanation ??
                        detail.latest_agent_decision?.explanation ??
                        "No reviewer support summary has been generated yet."}
                    </p>
                    {activeJudgeEvaluation?.judge_summary ? (
                      <div className="mt-4 rounded-xl border border-cyan-100 bg-white/90 p-4">
                        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
                          Judge Summary
                        </p>
                        <p className="mt-2 text-sm leading-6 text-slate-700">
                          {activeJudgeEvaluation.judge_summary}
                        </p>
                      </div>
                    ) : null}
                  </div>
                </div>
              </div>
            ) : null}

            {activeTab === "workflow_graph" ? (
              <div className="space-y-6">
                <div className="rounded-2xl border border-cyan-100 bg-gradient-to-r from-[#f2fbff] to-white p-5">
                  <p className="text-sm font-semibold text-[#0f4c81]">Workflow Graph</p>
                  <p className="mt-2 text-sm leading-6 text-slate-700">
                    This view shows the operating sequence of the LangGraph workflow and highlights where Bedrock retrieval, evidence scoring, deterministic routing, and final reviewer control fit into the claim review process.
                  </p>
                </div>
                <div className="overflow-x-auto pb-2">
                  <div className="flex min-w-max items-start gap-3">
                    {workflowGraphSteps.map((step, index) => (
                      <div key={step.label} className="flex items-center gap-3">
                        <WorkflowGraphStepCard
                          label={step.label}
                          status={step.status}
                          summary={step.summary}
                        />
                        {index < workflowGraphSteps.length - 1 ? (
                          <span className="text-xl font-semibold text-sky-400">→</span>
                        ) : null}
                      </div>
                    ))}
                  </div>
                </div>
                <WorkflowTimeline workflowTrace={activeRun?.workflow_trace ?? []} />
              </div>
            ) : null}

            {activeTab === "retrieval_trace" ? (
              <BedrockRetrievalTracePanel
                trace={activeRetrievalTrace}
                isLoading={isLoadingRetrievalTrace}
                error={retrievalTraceError}
              />
            ) : null}

            {activeTab === "score_breakdown" ? (
              <div className="grid gap-6 xl:grid-cols-[1fr_1fr]">
                <JsonPanel
                  title="Readiness Breakdown"
                  subtitle="Deterministic readiness checks and weighted scoring."
                  data={activeReadinessScore?.breakdown ?? []}
                />
                <JsonPanel
                  title="Judge Breakdown"
                  subtitle="Deterministic judge scoring, issues, and review controls."
                  data={activeJudgeEvaluation?.breakdown ?? []}
                />
              </div>
            ) : null}

            {activeTab === "evidence_lineage" ? (
              <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]">
                <div className="space-y-4">
                  {evidenceCards.length ? (
                    evidenceCards.map((evidence, index) => {
                      const evidenceRecord = evidence as Record<string, unknown>;
                      return (
                        <div
                          key={`${String(evidenceRecord.source_title ?? "evidence")}-${index}`}
                          className="rounded-2xl border border-sky-100 bg-gradient-to-br from-white to-sky-50/80 p-4 shadow-[0_8px_20px_rgba(18,52,79,0.05)]"
                        >
                          <div className="flex items-center justify-between gap-3">
                            <p className="font-medium text-slate-900">
                              {String(evidenceRecord.source_title ?? "Policy evidence")}
                            </p>
                            <span className="rounded-full border border-cyan-200 bg-white px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-cyan-800">
                              {String(evidenceRecord.supports_field ?? evidenceRecord.source_section ?? "support")}
                            </span>
                          </div>
                          <p className="mt-2 text-sm text-slate-600">
                            Section: {String(evidenceRecord.source_section ?? "General")}
                          </p>
                          <p className="mt-3 text-sm leading-6 text-slate-700">
                            {String(evidenceRecord.excerpt ?? "No excerpt available.")}
                          </p>
                        </div>
                      );
                    })
                  ) : (
                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <p className="text-sm text-slate-600">
                        No policy evidence is attached to the active LangGraph run.
                      </p>
                    </div>
                  )}
                </div>
                <div className="space-y-4">
                  <JsonPanel
                    title="Evidence Reference IDs"
                    subtitle="Traceable evidence lineage captured for this run."
                    data={activeRun?.evidence_lineage ?? []}
                  />
                  <JsonPanel
                    title="Retrieval Trace Snapshot"
                    subtitle="Selected retrieval metadata tied to the active run."
                    data={activeRetrievalTrace ?? {}}
                  />
                </div>
              </div>
            ) : null}

            {activeTab === "ai_boundaries" ? (
              <ResponsibilityBoundaryPanel
                boundary={activeRun?.responsibility_boundary ?? null}
              />
            ) : null}

            {activeTab === "audit_trail" ? (
              <JsonPanel
                title="Audit Trail"
                subtitle="Structured claim run audit events prepared for traceability and reviewer support."
                data={activeAuditLogs}
              />
            ) : null}

            {activeTab === "raw_state" ? (
              <JsonPanel
                title="Raw State"
                subtitle="Sanitized LangGraph run state for debugging and interview demos."
                data={
                  activeRawGraphState ?? {
                    message: "No run state is available for the selected run.",
                  }
                }
              />
            ) : null}
          </SectionCard>

          <div className="grid gap-6">
            <SectionCard title="Human Review Panel" eyebrow="Final Binding Decision">
              <div className="space-y-5">
                {activeHumanReview ? (
                  <div className="rounded-2xl border border-teal-100 bg-gradient-to-br from-white to-teal-50/70 p-5 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
                    <MetricRow label="Final Decision" value={activeHumanReview.final_decision ?? "N/A"} />
                    <MetricRow
                      label="Approved Amount"
                      value={formatCurrency(activeHumanReview.final_approved_amount)}
                    />
                    <MetricRow label="Reviewer" value={activeHumanReview.reviewer_name ?? "N/A"} />
                    <MetricRow label="Submitted" value={formatDate(activeHumanReview.created_at ?? null)} />
                    <div className="pt-4 text-sm leading-6 text-slate-700">{activeHumanReview.reviewer_comment ?? "No reviewer comment provided."}</div>
                  </div>
                ) : (
                  <p className="text-sm text-slate-600">
                    No final human decision has been submitted yet for the selected graph run.
                  </p>
                )}
                <HumanReviewForm
                  onSubmit={handleSubmitHumanReview}
                  isSubmitting={isSubmittingReview}
                  disabled={!activeRunId || Boolean(activeHumanReview)}
                />
              </div>
            </SectionCard>
          </div>
        </div>
      ) : null}
    </DashboardLayout>
  );
}

function buildWorkflowGraphSteps({
  workflowTrace,
  retrievalTrace,
}: {
  workflowTrace: WorkflowTraceEntry[];
  retrievalTrace: RetrievalTraceResponse | null;
}): WorkflowGraphStep[] {
  const traceMap = new Map(workflowTrace.map((entry) => [entry.node, entry]));
  const retrievalStatus =
    retrievalTrace?.retrieved_count || retrievalTrace?.selected_count
      ? "completed"
      : retrievalTrace
        ? "failed"
        : "skipped";
  const evidenceScoringStatus =
    retrievalTrace?.candidates?.length
      ? "completed"
      : retrievalTrace
        ? "failed"
        : "skipped";

  return [
    graphStep("Claim Intake", traceMap.get("Claim Intake Agent")),
    graphStep("Eligibility", traceMap.get("Eligibility Agent")),
    graphStep("Provider Network", traceMap.get("Provider Network Agent")),
    {
      label: "Bedrock KB Retrieval",
      status: retrievalStatus,
      summary:
        retrievalTrace?.retrieval_method
          ? `Retrieval method: ${retrievalTrace.retrieval_method}.`
          : "Knowledge base retrieval was not captured for the selected run.",
    },
    {
      label: "Evidence Scoring",
      status: evidenceScoringStatus,
      summary:
        retrievalTrace
          ? `Selected ${retrievalTrace.selected_count} of ${retrievalTrace.retrieved_count} retrieved candidate(s).`
          : "Evidence scoring did not run for the selected run.",
    },
    graphStep("Rule Check", traceMap.get("Rule Check Agent")),
    graphStep("Adjudication", traceMap.get("Adjudication Agent")),
    graphStep("Readiness Scoring", traceMap.get("Readiness Scoring Agent")),
    graphStep("Judge", traceMap.get("Judge Agent")),
    graphStep("Policy Guardrail", traceMap.get("Policy Guardrail")),
    graphStep("Human Review Router", traceMap.get("Human Review Router")),
    graphStep("Audit Logger", traceMap.get("Audit Logger")),
  ];
}

function graphStep(label: string, trace: WorkflowTraceEntry | undefined): WorkflowGraphStep {
  return {
    label,
    status: trace?.status ?? "skipped",
    summary:
      trace?.summary ?? "No execution details are available for this step in the selected run.",
  };
}

function WorkflowGraphStepCard({
  label,
  status,
  summary,
}: WorkflowGraphStep) {
  return (
    <div className="w-56 rounded-2xl border border-sky-100 bg-white p-4 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-semibold text-slate-900">{label}</p>
        <span
          className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] ${
            status === "COMPLETED" || status === "completed"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : status === "FAILED" || status === "failed"
                ? "border-rose-200 bg-rose-50 text-rose-800"
                : "border-slate-200 bg-slate-50 text-slate-600"
          }`}
        >
          {status}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6 text-slate-600">{summary}</p>
    </div>
  );
}

function SummaryMetricCard({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-2xl border border-sky-100 bg-white p-4 shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">{label}</p>
      <p className="mt-3 text-lg font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function JsonPanel({
  title,
  subtitle,
  data,
}: {
  title: string;
  subtitle: string;
  data: unknown;
}) {
  return (
    <div className="overflow-hidden rounded-2xl border border-sky-100 bg-white shadow-[0_8px_20px_rgba(18,52,79,0.05)]">
      <div className="border-b border-slate-200 bg-gradient-to-r from-slate-50 to-sky-50/70 px-5 py-4">
        <p className="text-lg font-semibold text-slate-900">{title}</p>
        <p className="mt-1 text-sm text-slate-600">{subtitle}</p>
      </div>
      <div className="bg-[#0f2336]">
        <pre className="overflow-x-auto whitespace-pre-wrap px-5 py-5 text-xs leading-6 text-slate-100">
          {JSON.stringify(data, null, 2)}
        </pre>
      </div>
    </div>
  );
}

function TabButton({
  label,
  isActive,
  onClick,
}: {
  label: string;
  isActive: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full border px-4 py-2 text-sm font-semibold transition ${
        isActive
          ? "border-[#0f4c81] bg-[#0f4c81] text-white shadow-[0_8px_16px_rgba(15,76,129,0.16)]"
          : "border-slate-300 bg-white text-slate-700 hover:border-sky-300 hover:text-sky-900"
      }`}
    >
      {label}
    </button>
  );
}
