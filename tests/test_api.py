from __future__ import annotations

from fastapi.testclient import TestClient

AUTH = {"X-API-Key": "test-key"}


def test_health_is_public(api_client: TestClient) -> None:
    assert api_client.get("/health").status_code == 200


def test_requires_api_key(api_client: TestClient) -> None:
    assert api_client.post("/v1/query", json={"question": "volume"}).status_code == 401
    bad = api_client.post("/v1/query", json={"question": "volume"}, headers={"X-API-Key": "x"})
    assert bad.status_code == 401


def test_query_endpoint(api_client: TestClient) -> None:
    resp = api_client.post("/v1/query", json={"question": "Total volume by channel"}, headers=AUTH)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert set(body["columns"]) == {"channel", "total"}
    assert body["chart"]["kind"] == "bar"
    assert body["chart"]["png_base64"]


def test_schema_endpoint(api_client: TestClient) -> None:
    resp = api_client.get("/v1/schema", headers=AUTH)
    assert resp.status_code == 200
    assert {t["table"] for t in resp.json()} == {
        "customers",
        "accounts",
        "merchants",
        "transactions",
    }


def test_validates_question(api_client: TestClient) -> None:
    assert api_client.post("/v1/query", json={"question": "x"}, headers=AUTH).status_code == 422
