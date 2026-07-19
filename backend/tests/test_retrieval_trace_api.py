from __future__ import annotations


def test_retrieval_trace_endpoint_returns_scored_candidates(client):
    start_response = client.post("/api/v1/claims/CLM-APPROVE-1001/run-adjudication")
    assert start_response.status_code == 200
    payload = start_response.json()

    response = client.get(
        f"/api/v1/claims/CLM-APPROVE-1001/runs/{payload['run_id']}/retrieval-trace"
    )
    assert response.status_code == 200

    data = response.json()
    assert data["claim_id"] == "CLM-APPROVE-1001"
    assert data["run_id"] == payload["run_id"]
    assert data["retrieval_method"] in {
        "BEDROCK_KB_VECTOR",
        "LOCAL_KEYWORD",
        "HYBRID",
        "FALLBACK_LOCAL",
    }
    assert "query_text" in data
    assert "candidates" in data
    for candidate in data["candidates"]:
        assert "final_relevance_score" in candidate
        assert "selected_for_decision" in candidate
