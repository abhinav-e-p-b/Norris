"""Tests for the Week 1 FastAPI skeleton, health endpoint, and planned OpenAPI contract."""

from fastapi.testclient import TestClient


def test_gateway_health_endpoint(api_client: TestClient) -> None:
    response = api_client.get("/gateway/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database_ok"] is True
    assert body["hl7_version"] == "2.5"
    assert body["mllp_port"] == 2575


def test_openapi_spec_exposes_all_planned_nurse_screen_endpoints(api_client: TestClient) -> None:
    response = api_client.get("/openapi.json")
    assert response.status_code == 200
    paths = set(response.json()["paths"].keys())
    expected_paths = {
        "/gateway/health",
        "/roster/active",
        "/roster/bed/{bed_id}",
        "/events/call-alert",
        "/events/call-resolved",
    }
    assert expected_paths.issubset(paths)


def test_planned_week5_endpoints_return_501_until_implemented(api_client: TestClient) -> None:
    assert api_client.get("/roster/active").status_code == 501
    assert api_client.get("/roster/bed/104-B").status_code == 501
    assert (
        api_client.post("/events/call-alert", json={"bed_id": "104-B", "priority": "urgent"})
        .status_code
        == 501
    )
    assert api_client.post("/events/call-resolved", json={"bed_id": "104-B"}).status_code == 501
