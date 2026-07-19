from __future__ import annotations


def test_responsibility_boundary_in_run_detail_and_endpoint(client):
    start_response = client.post("/api/v1/claims/CLM-APPROVE-1001/run-adjudication")
    assert start_response.status_code == 200
    start_payload = start_response.json()
    run_id = start_payload["run_id"]

    detail_response = client.get(f"/api/v1/claims/CLM-APPROVE-1001/runs/{run_id}")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()

    boundary = detail_payload["responsibility_boundary"]
    assert boundary["summary"] == (
        "Bedrock retrieves and explains. Deterministic services score and route. "
        "Human reviewer decides."
    )
    assert len(boundary["layers"]) == 7
    assert any(layer["layer"] == "Rule engine" and layer["was_used"] is True for layer in boundary["layers"])
    assert any(layer["layer"] == "Readiness scoring" for layer in boundary["layers"])
    assert any(layer["layer"] == "Judge scoring" for layer in boundary["layers"])

    endpoint_response = client.get(
        f"/api/v1/claims/CLM-APPROVE-1001/runs/{run_id}/responsibility-boundary"
    )
    assert endpoint_response.status_code == 200
    endpoint_payload = endpoint_response.json()
    assert endpoint_payload == boundary
