# ClaimWise AI Test Scenarios

This document lists demo-safe claim scenarios that can be used to validate ClaimWise AI in the UI. The "expected support output" describes what the workflow is likely to recommend before a human reviewer records the final binding decision.

## Active Test Claims

### CLM-CLEAN-2033

- Claim type: Clean professional office claim
- Expected support output: `APPROVE`
- Reason:
  - required fields are present
  - member is active on the date of service
  - provider is in network
  - billed amount matches the configured allowable for `99213`
  - no prior authorization issue
  - no duplicate-like pattern

### CLM-VISION-2026

- Claim type: Vision claim with slight pricing variance
- Expected support output: `APPROVE_PARTIAL`
- Expected support amounts:
  - approved amount: `$145.00`
  - denied amount: `$10.00`
- Reason:
  - service should retrieve vision-related policy evidence
  - eligibility and provider checks should pass
  - billed amount `$155.00` is above the configured allowable `$145.00` for `92014`

### CLM-VISION-2029

- Claim type: Vision claim with larger pricing variance
- Expected support output: `APPROVE_PARTIAL`
- Expected support amounts:
  - approved amount: `$145.00`
  - denied amount: `$20.00`
- Reason:
  - service should retrieve vision-related policy evidence
  - eligibility and provider checks should pass
  - billed amount `$165.00` is above the configured allowable `$145.00` for `92014`

### CLM-PRIORAUTH-2030

- Claim type: Prior authorization required claim
- Expected support output: `MANUAL_REVIEW`
- Reason:
  - prior authorization is marked as required
  - workflow should flag the claim for reviewer verification rather than recommend straight approval

### CLM-OON-2031

- Claim type: Out-of-network provider claim
- Expected support output: `MANUAL_REVIEW`
- Reason:
  - provider `PRV-2004` is out of network
  - reimbursement handling should be reviewed by a human

### CLM-INACTIVE-2032

- Claim type: Eligibility failure claim
- Expected support output: `MANUAL_REVIEW`
- Reason:
  - member `MBR-1002` is inactive
  - coverage end date is before July 17, 2026
  - claim should be escalated for reviewer disposition instead of clean approval

### CLM-MISSINGDX-1007

- Claim type: Missing required field claim
- Expected support output: `REQUEST_INFO`
- Reason:
  - diagnosis code is missing
  - intake validation should stop the claim from proceeding as a clean review case

## Suggested Demo Order

1. `CLM-CLEAN-2033`
   - best for the happy-path review packet
2. `CLM-VISION-2026`
   - best for partial approval reasoning
3. `CLM-PRIORAUTH-2030`
   - best for prior authorization review
4. `CLM-OON-2031`
   - best for network exception review
5. `CLM-INACTIVE-2032`
   - best for eligibility-risk review
6. `CLM-MISSINGDX-1007`
   - best for request-for-information behavior

## Important Note

ClaimWise AI provides structured decision support only. The expected output above is the workflow's likely support recommendation, not the final claim decision. The final binding disposition must always be recorded by a human reviewer in the Human Review Panel.
