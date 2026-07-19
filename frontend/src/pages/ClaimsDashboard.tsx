import { useEffect, useMemo, useState } from "react";

import type { ClaimListItem } from "../api/client";
import { fetchClaims } from "../api/client";
import { ClaimsTable } from "../components/ClaimsTable";
import { type ClaimFilter, FilterTabs } from "../components/FilterTabs";
import { SectionCard } from "../components/SectionCard";
import { DashboardLayout } from "../components/layout/DashboardLayout";
import { navigateTo } from "../lib/router";

export function ClaimsDashboard() {
  const [claims, setClaims] = useState<ClaimListItem[]>([]);
  const [activeFilter, setActiveFilter] = useState<ClaimFilter>("ALL");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadClaims() {
      try {
        setError(null);
        const data = await fetchClaims();
        setClaims(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to load claims.");
      } finally {
        setIsLoading(false);
      }
    }

    void loadClaims();
  }, []);

  const filteredClaims = useMemo(() => {
    if (activeFilter === "ALL") {
      return claims;
    }
    return claims.filter((claim) => claim.status === activeFilter);
  }, [activeFilter, claims]);

  return (
    <DashboardLayout
      sidebar={
        <div className="space-y-8">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-slate-500">
              ClaimWise AI
            </p>
            <h1 className="mt-3 text-3xl font-semibold text-slate-900">
              Dental & Vision Claims Work Queue
            </h1>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Centralized reviewer workspace for payer-side dental and vision claim intake,
              AI-assisted adjudication support, exception identification, and final human decisioning.
            </p>
          </div>
          <div className="overflow-hidden rounded-2xl border border-sky-200 bg-gradient-to-br from-[#0f4c81] via-[#155b93] to-[#1f7a8c] text-white shadow-[0_16px_32px_rgba(15,76,129,0.20)]">
            <div className="bg-white/10 px-5 py-3 text-xs font-semibold uppercase tracking-[0.16em] text-cyan-50">
              Line of Business
            </div>
            <div className="p-5">
              <p className="text-2xl font-semibold">Dental & Vision</p>
              <p className="mt-2 text-sm text-sky-50/90">
                Professional claim inventory configured for payer review, benefit validation,
                reimbursement review, and exception handling.
              </p>
            </div>
          </div>
          <div className="rounded-2xl border border-sky-100 bg-gradient-to-r from-white to-sky-50/80 p-5 shadow-[0_8px_20px_rgba(18,52,79,0.06)]">
            <p className="text-sm font-medium text-slate-700">Claims in Queue</p>
            <p className="mt-2 text-3xl font-semibold text-[#0f4c81]">{claims.length}</p>
            <p className="mt-2 text-sm text-slate-600">
              Open any claim to review the generated support packet, supporting policy evidence,
              scorecard results, and the final reviewer decision record.
            </p>
          </div>
          <div className="rounded-2xl border border-teal-100 bg-gradient-to-r from-white to-teal-50/80 p-5 shadow-[0_8px_20px_rgba(18,52,79,0.06)]">
            <p className="text-sm text-slate-500">Current Queue View</p>
            <p className="mt-2 text-xl font-semibold text-[#155b93]">
              {activeFilter === "ALL" ? "All claims" : activeFilter.replace(/_/g, " ")}
            </p>
          </div>
          <div className="rounded-2xl border border-cyan-100 bg-gradient-to-br from-[#ecfbfb] to-white p-5 shadow-[0_8px_20px_rgba(18,52,79,0.06)]">
            <p className="text-sm font-medium text-[#0f4c81]">Adjudication Controls</p>
            <p className="mt-2 text-sm text-slate-700">
              Each claim run evaluates intake completeness, member eligibility, provider network status,
              policy evidence, deterministic business rules, and judge scoring before presenting the case to a reviewer.
            </p>
            <p className="mt-2 text-sm text-slate-600">
              Open a claim record to review the full workflow trace and submit the final binding claim disposition.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigateTo("/analytics")}
            className="overflow-hidden rounded-2xl border border-sky-200 bg-white text-left shadow-[0_8px_20px_rgba(18,52,79,0.06)] transition hover:-translate-y-0.5 hover:shadow-[0_12px_28px_rgba(18,52,79,0.10)]"
          >
            <div className="bg-gradient-to-r from-[#0f4c81] to-[#1f7a8c] px-5 py-3 text-xs font-semibold uppercase tracking-[0.16em] text-white/90">
              Analytics
            </div>
            <div className="p-5">
              <p className="text-xl font-semibold text-slate-900">Oversight & Feedback</p>
              <p className="mt-2 text-sm text-slate-600">
                Monitor reviewer override rates, support-output patterns, reason-code mix, and adjudication quality signals.
              </p>
            </div>
          </button>
        </div>
      }
    >
      <SectionCard title="Claims Intake Queue" eyebrow="Operations">
        <div className="space-y-6">
          <div className="rounded-2xl bg-gradient-to-r from-[#0f4c81] to-[#1f7a8c] p-6 text-white shadow-[0_16px_32px_rgba(15,76,129,0.16)]">
            <p className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-50/90">
              Queue Overview
            </p>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-sky-50/95">
              Review submitted dental and vision claims within a controlled payer-side workflow.
              For each claim, the queue presents structured AI decision support, exception indicators,
              judge scoring, and current review status so a human reviewer can complete the final adjudication decision.
            </p>
          </div>
          <FilterTabs activeFilter={activeFilter} onChange={setActiveFilter} />
          {isLoading ? (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-6 text-sm text-slate-600">
              Loading claims from the backend API...
            </div>
          ) : error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
              {error}
            </div>
          ) : (
            <ClaimsTable
              claims={filteredClaims}
              onViewClaim={(claimId) => navigateTo(`/claims/${claimId}`)}
            />
          )}
        </div>
      </SectionCard>
    </DashboardLayout>
  );
}
