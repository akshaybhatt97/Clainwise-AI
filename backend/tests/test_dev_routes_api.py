from __future__ import annotations


def test_dev_aws_status_endpoint_is_available_in_dev_mode(client):
    response = client.get("/api/v1/dev/aws-status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["app_env"] == "dev"
    assert "knowledge_base_configured" in payload
    assert "generation_model_configured" in payload


def test_dev_evidence_scoring_endpoint_returns_safe_fallback_when_bedrock_disabled(client):
    response = client.post(
        "/api/v1/dev/test-evidence-scoring",
        json={"claim_id": "CLM-APPROVE-1001"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["claim_id"] == "CLM-APPROVE-1001"
    assert payload["retrieval_method"] == "DISABLED"
    assert payload["scoring_result"]["retrieved_count"] == 0
