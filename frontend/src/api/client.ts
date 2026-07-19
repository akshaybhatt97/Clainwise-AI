const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

export type ClaimStatus =
  | "PENDING"
  | "AI_REVIEWED"
  | "HUMAN_REVIEW_REQUIRED"
  | "APPROVED"
  | "DENIED"
  | "ADJUSTED";

export type RecommendationType =
  | "APPROVE"
  | "DENY"
  | "APPROVE_PARTIAL"
  | "REQUEST_INFO"
  | "MANUAL_REVIEW";

export type JudgeVerdict =
  | "PASS"
  | "PASS_WITH_WARNING"
  | "FAIL"
  | "NEEDS_HUMAN_REVIEW";

export type ClaimListItem = {
  claim_id: string;
  member_id: string;
  provider_id: string;
  billed_amount: string;
  status: ClaimStatus;
  date_of_service: string;
  latest_ai_recommendation: RecommendationType | null;
  latest_judge_score: number | null;
  requires_human_review: boolean | null;
};

export type Member = {
  id: number;
  member_id: string;
  full_name: string;
  plan_id: string;
  coverage_start: string;
  coverage_end: string;
  is_active: boolean;
};

export type Provider = {
  id: number;
  provider_id: string;
  name: string;
  network_status: "IN_NETWORK" | "OUT_OF_NETWORK";
};

export type Claim = {
  id: number;
  claim_id: string;
  member_id: string;
  provider_id: string;
  procedure_code: string;
  diagnosis_code: string;
  billed_amount: string;
  date_of_service: string;
  place_of_service: string;
  prior_auth_required: boolean;
  status: ClaimStatus;
  created_at: string;
  updated_at: string;
  member?: Member | null;
  provider?: Provider | null;
};

export type AgentDecision = {
  id: number;
  claim_id: string;
  recommendation: RecommendationType;
  approved_amount: string | null;
  denied_amount: string | null;
  confidence: number;
  reason_code: string;
  explanation: string;
  evidence: Array<Record<string, unknown>>;
  created_at: string;
};

export type JudgeEvaluation = {
  id: number;
  claim_id: string;
  verdict: JudgeVerdict;
  score: number;
  hallucination_detected: boolean;
  policy_evidence_used_correctly: boolean;
  issues: string[];
  requires_human_review: boolean;
  created_at: string;
};

export type HumanReview = {
  id: number;
  claim_id: string;
  final_decision: "APPROVED" | "DENIED" | "ADJUSTED";
  final_approved_amount: string | null;
  reviewer_comment: string;
  reviewer_name: string;
  human_overrode_ai: boolean;
  approved_amount_delta: string | null;
  created_at: string;
};

export type AuditLog = {
  id: number;
  claim_id: string;
  event_type: string;
  event_payload: Record<string, unknown>;
  created_at: string;
};

export type ClaimDetailResponse = {
  claim: Claim;
  member: Member | null;
  provider: Provider | null;
  latest_agent_decision: AgentDecision | null;
  latest_judge_evaluation: JudgeEvaluation | null;
  human_review: HumanReview | null;
  audit_logs: AuditLog[];
};

export type PolicyEvidenceSnippet = {
  document_title: string;
  document_type: string;
  version: string;
  section: string;
  source_file: string;
  matched_on: string[];
  snippet: string;
  relevance_score: number;
};

export type RuleResult = {
  rule_name: string;
  passed: boolean;
  severity: string;
  message: string;
  details: Record<string, unknown>;
};

export type WorkflowNodeResult = {
  name: string;
  status: string;
  summary: string;
  details: Record<string, unknown>;
};

export type AuditEvent = {
  node_name: string;
  status: string;
  message: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type WorkflowResponse = {
  claim: Claim;
  member: Member | null;
  provider: Provider | null;
  retrieved_policy_evidence: PolicyEvidenceSnippet[];
  rule_results: RuleResult[];
  adjudication_decision: Omit<AgentDecision, "id" | "created_at">;
  judge_evaluation: Omit<JudgeEvaluation, "id" | "created_at">;
  next_action: string;
  route: "AUTO_READY" | "HUMAN_REVIEW_REQUIRED" | string;
  audit_events: AuditEvent[];
  node_results: WorkflowNodeResult[];
  workflow_trace: WorkflowTraceEntry[];
  overall_status: ClaimStatus;
};

export type WorkflowTraceEntry = {
  node: string;
  status: string;
  summary: string;
  details: Record<string, unknown>;
  timestamp: string | null;
};

export type PolicyDocument = {
  id: number;
  title: string;
  document_type: string;
  content: string;
  version: string;
};

export type HumanReviewSubmitPayload = {
  final_decision: "APPROVED" | "DENIED" | "ADJUSTED";
  final_approved_amount: string | null;
  reviewer_comment: string;
  reviewer_name: string;
};

export type HumanReviewResumePayload = {
  final_decision: "APPROVED" | "DENIED" | "ADJUSTED" | "REQUEST_INFO";
  final_approved_amount: string | null;
  reviewer_comment: string;
  reviewer_name: string;
  override_reason_category: string | null;
};

export type LangGraphRunStatus = "COMPLETED" | "WAITING_FOR_HUMAN_REVIEW" | "FAILED";

export type LangGraphRecommendation = {
  recommendation: RecommendationType;
  approved_amount: number | null;
  denied_amount: number | null;
  reason_code: string;
  explanation: string;
  evidence_used: Array<Record<string, unknown>>;
  evidence_reference_ids: string[];
  human_review_recommended: boolean;
};

export type LangGraphReadinessScore = {
  total_score: number;
  decision_confidence: number;
  risk_level: "LOW" | "MEDIUM" | "HIGH";
  requires_human_review: boolean;
  routing_reasons: string[];
  breakdown: Array<Record<string, unknown>>;
};

export type LangGraphJudgeEvaluation = {
  judge_score: number;
  verdict: JudgeVerdict;
  requires_human_review: boolean;
  hallucination_detected: boolean;
  policy_evidence_used_correctly: boolean;
  issues: string[];
  breakdown: Array<Record<string, unknown>>;
  judge_summary?: string;
  summary_source?: "DETERMINISTIC_TEMPLATE" | "BEDROCK_LLM";
  llm_used?: boolean;
  fallback_used?: boolean;
};

export type RetrievalTraceCandidate = {
  id: number;
  source_type: string;
  source_title: string;
  source_section: string;
  excerpt: string;
  bedrock_score: number | null;
  bedrock_vector_score: number;
  code_match_score: number;
  metadata_match_score: number;
  policy_version_score: number;
  source_authority_score: number;
  final_relevance_score: number;
  evidence_strength: string;
  selected_for_decision: boolean;
  rejection_reason: string | null;
  metadata_json: Record<string, unknown>;
  location_json: Record<string, unknown>;
  created_at: string;
};

export type RetrievalTraceResponse = {
  claim_id: string;
  run_id: string;
  query_text: string;
  structured_query_json: Record<string, unknown>;
  retrieval_method: string;
  knowledge_base_id: string | null;
  embedding_model: string | null;
  top_k: number;
  retrieved_count: number;
  selected_count: number;
  strong_count: number;
  moderate_count: number;
  weak_count: number;
  rejected_count: number;
  fallback_used: boolean;
  error_message: string | null;
  created_at: string;
  candidates: RetrievalTraceCandidate[];
};

export type ResponsibilityBoundaryLayer = {
  layer: string;
  used_for: string;
  method: string;
  decision_authority: string;
  was_used: boolean;
};

export type ResponsibilityBoundaryResponse = {
  layers: ResponsibilityBoundaryLayer[];
  summary: string;
};

export type LangGraphRoutingDecision = {
  route: string;
  requires_human_review: boolean;
  reasons?: string[];
  routing_reasons?: string[];
};

export type LangGraphRunStartResponse = {
  claim_id: string;
  run_id: string;
  thread_id: string;
  status: LangGraphRunStatus;
  recommendation: LangGraphRecommendation | null;
  readiness_score: LangGraphReadinessScore | null;
  judge_evaluation: LangGraphJudgeEvaluation | null;
  routing_decision: LangGraphRoutingDecision | null;
  interrupt: Record<string, unknown> | null;
};

export type LangGraphRunSummary = {
  run_id: string;
  thread_id: string | null;
  status: LangGraphRunStatus | string;
  started_at: string | null;
  completed_at: string | null;
  recommendation: string | null;
  readiness_score: number | null;
  judge_score: number | null;
  requires_human_review: boolean | null;
};

export type LangGraphRunDetail = {
  claim_id: string;
  run_id: string;
  thread_id: string | null;
  status: LangGraphRunStatus | string;
  state_summary: Record<string, unknown> | null;
  workflow_trace: WorkflowTraceEntry[];
  evidence_lineage: Array<unknown>;
  readiness_score: LangGraphReadinessScore | null;
  judge_evaluation: LangGraphJudgeEvaluation | null;
  audit_logs: Array<Record<string, unknown>>;
  human_review: Record<string, unknown> | null;
  responsibility_boundary?: ResponsibilityBoundaryResponse | null;
};

export type LangGraphRunState = {
  claim_id: string;
  run_id: string;
  thread_id: string | null;
  status: LangGraphRunStatus | string;
  state: Record<string, unknown> | null;
};

export type FeedbackAnalytics = {
  total_claims: number;
  total_claims_reviewed: number;
  total_ai_recommendations: number;
  total_human_overrides: number;
  human_review_required: number;
  override_rate: number;
  average_judge_score: number;
  count_by_recommendation_type: Array<{
    recommendation: string;
    count: number;
  }>;
  count_by_final_decision_type: Array<{
    final_decision: string;
    count: number;
  }>;
  common_reason_codes: Array<{
    reason_code: string;
    count: number;
  }>;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    const fallbackMessage = `Request failed with status ${response.status}.`;
    let message = fallbackMessage;
    try {
      const data = (await response.clone().json()) as { detail?: string };
      message = data.detail ?? fallbackMessage;
    } catch {
      const text = await response.text().catch(() => "");
      message = text || fallbackMessage;
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export function fetchClaims(): Promise<ClaimListItem[]> {
  return request<ClaimListItem[]>("/claims");
}

export function fetchClaimDetail(claimId: string): Promise<ClaimDetailResponse> {
  return request<ClaimDetailResponse>(`/claims/${claimId}`);
}

export function runClaimAdjudication(
  claimId: string,
): Promise<LangGraphRunStartResponse> {
  return request<LangGraphRunStartResponse>(`/claims/${claimId}/run-adjudication`, {
    method: "POST",
  });
}

export function fetchClaimRuns(claimId: string): Promise<LangGraphRunSummary[]> {
  return request<LangGraphRunSummary[]>(`/claims/${claimId}/runs`);
}

export function fetchClaimRunDetail(
  claimId: string,
  runId: string,
): Promise<LangGraphRunDetail> {
  return request<LangGraphRunDetail>(`/claims/${claimId}/runs/${runId}`);
}

export function fetchClaimRunState(
  claimId: string,
  runId: string,
): Promise<LangGraphRunState> {
  return request<LangGraphRunState>(`/claims/${claimId}/runs/${runId}/state`);
}

export function fetchClaimRunRetrievalTrace(
  claimId: string,
  runId: string,
): Promise<RetrievalTraceResponse> {
  return request<RetrievalTraceResponse>(`/claims/${claimId}/runs/${runId}/retrieval-trace`);
}

export function resumeClaimHumanReview(
  claimId: string,
  runId: string,
  payload: HumanReviewResumePayload,
): Promise<LangGraphRunStartResponse> {
  return request<LangGraphRunStartResponse>(
    `/claims/${claimId}/runs/${runId}/resume-human-review`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function submitHumanReview(
  claimId: string,
  payload: HumanReviewSubmitPayload,
): Promise<HumanReview> {
  return request<HumanReview>(`/claims/${claimId}/human-review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchClaimAudit(claimId: string): Promise<AuditLog[]> {
  return request<AuditLog[]>(`/claims/${claimId}/audit`);
}

export function fetchPolicyDocuments(): Promise<PolicyDocument[]> {
  return request<PolicyDocument[]>("/policy-documents");
}

export function fetchFeedbackAnalytics(): Promise<FeedbackAnalytics> {
  return request<FeedbackAnalytics>("/analytics/feedback");
}
