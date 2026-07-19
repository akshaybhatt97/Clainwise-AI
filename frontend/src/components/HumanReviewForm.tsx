import { useState } from "react";

import type { HumanReviewResumePayload } from "../api/client";

type HumanReviewFormState = {
  final_decision: HumanReviewResumePayload["final_decision"];
  final_approved_amount: string;
  reviewer_comment: string;
  reviewer_name: string;
  override_reason_category: string;
};

type HumanReviewFormProps = {
  onSubmit: (payload: HumanReviewResumePayload) => Promise<void>;
  isSubmitting: boolean;
  disabled?: boolean;
};

export function HumanReviewForm({
  onSubmit,
  isSubmitting,
  disabled = false,
}: HumanReviewFormProps) {
  const [formState, setFormState] = useState<HumanReviewFormState>({
    final_decision: "APPROVED",
    final_approved_amount: "",
    reviewer_comment: "",
    reviewer_name: "",
    override_reason_category: "",
  });

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onSubmit({
      ...formState,
      final_approved_amount: formState.final_approved_amount || null,
      override_reason_category: formState.override_reason_category || null,
    });
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit}>
      <div className="grid gap-4 md:grid-cols-2">
        <label className="space-y-2 text-sm text-slate-700">
          <span>Final Decision</span>
          <select
            value={formState.final_decision}
            disabled={disabled}
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                final_decision: event.target.value as HumanReviewFormState["final_decision"],
              }))
            }
            className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none transition focus:border-slate-500"
          >
            <option value="APPROVED">APPROVED</option>
            <option value="DENIED">DENIED</option>
            <option value="ADJUSTED">ADJUSTED</option>
            <option value="REQUEST_INFO">REQUEST_INFO</option>
          </select>
        </label>
        <label className="space-y-2 text-sm text-slate-700">
          <span>Final Approved Amount</span>
          <input
            value={formState.final_approved_amount ?? ""}
            disabled={disabled}
            onChange={(event) =>
              setFormState((current) => ({
                ...current,
                final_approved_amount: event.target.value,
              }))
            }
            placeholder="e.g. 975.00"
            className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none transition focus:border-slate-500"
          />
        </label>
      </div>
      <label className="space-y-2 text-sm text-slate-700">
        <span>Override Reason Category</span>
        <input
          value={formState.override_reason_category}
          disabled={disabled}
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              override_reason_category: event.target.value,
            }))
          }
          placeholder="e.g. coverage exception, pricing correction, missing documentation"
          className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none transition focus:border-slate-500"
        />
      </label>
      <label className="space-y-2 text-sm text-slate-700">
        <span>Reviewer Name</span>
        <input
          value={formState.reviewer_name}
          disabled={disabled}
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              reviewer_name: event.target.value,
            }))
          }
          placeholder="Avery Johnson"
          className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none transition focus:border-slate-500"
        />
      </label>
      <label className="space-y-2 text-sm text-slate-700">
        <span>Reviewer Comment</span>
        <textarea
          rows={4}
          value={formState.reviewer_comment}
          disabled={disabled}
          onChange={(event) =>
            setFormState((current) => ({
              ...current,
              reviewer_comment: event.target.value,
            }))
          }
          placeholder="Summarize the final adjudication rationale for audit purposes."
          className="w-full rounded-md border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none transition focus:border-slate-500"
        />
      </label>
      <button
        type="submit"
        disabled={isSubmitting || disabled}
        className="rounded-md bg-slate-900 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isSubmitting ? "Submitting..." : "Submit Final Human Decision"}
      </button>
    </form>
  );
}
