"""Run with pytest from backend/. All external model calls are replaced locally."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import auth
import database
import init_local
import llm_service
import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(llm_service, "_client", None)
    monkeypatch.setenv("JWT_SECRET", "test-only-" + "x" * 32)
    monkeypatch.delenv("ODYS_LOCAL_HTTP", raising=False)
    with TestClient(server.app, base_url="https://testserver") as session:
        yield session


def signup(client, name="deniz"):
    response = client.post("/api/auth/signup", json={
        "full_name": name.title(), "email": f"{name}@example.com", "password": "demo-test-only",
    })
    assert response.status_code == 200, response.text
    return response


def test_local_setup_preserves_existing_settings(tmp_path):
    (tmp_path / ".env.example").write_text("JWT_SECRET=\nGROQ_API_KEY=\nODYS_LOCAL_HTTP=0\n")
    assert init_local.create_local_env(tmp_path)
    configured = (tmp_path / ".env").read_text()
    assert len(configured.splitlines()[0].split("=", 1)[1]) == 64
    assert "ODYS_LOCAL_HTTP=1" in configured
    assert not init_local.create_local_env(tmp_path)
    assert (tmp_path / ".env").read_text() == configured


def test_missing_signing_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        auth.signing_secret()


def test_session_defaults_and_logout(client):
    assert client.get("/api/auth/me").status_code == 401
    result = signup(client)
    assert "token" not in result.json()
    cookie = result.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=none" in cookie
    assert client.get("/api/auth/me").json()["email"] == "deniz@example.com"
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_explicit_local_cookie_mode(client, monkeypatch):
    monkeypatch.setenv("ODYS_LOCAL_HTTP", "1")
    client.base_url = "http://localhost:8000"
    header = signup(client).headers["set-cookie"].lower()
    assert "secure" not in header and "samesite=lax" in header and "httponly" in header
    assert client.get("/api/auth/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_frontend_origins_are_explicit(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://trips.example/, *, https://app.example")
    assert server.frontend_origins() == ["https://trips.example", "https://app.example"]


def test_saved_trip_round_trip_and_replacement(client):
    signup(client)
    payload = {
        "title": "A weekend in Istanbul",
        "days": [
            {"day_number": 2, "activities": []},
            {"day_number": 1, "activities": [{"title": "Ferry"}, {"title": "Lunch"}]},
        ],
    }
    saved = client.post("/api/itineraries", json=payload)
    assert saved.status_code == 200
    trip = saved.json()
    path = f"/api/itineraries/{trip['itinerary_id']}"
    assert client.get(path).json() == trip
    assert [d["day_number"] for d in trip["days"]] == [1, 2]
    assert [a["title"] for a in trip["days"][0]["activities"]] == ["Ferry", "Lunch"]
    assert trip["days"][1]["activities"] == []
    updated = client.put(path, json={"title": "Short trip", "days": [{"day_number": 1}]})
    assert updated.json()["days"][0]["activities"] == []
    assert len(client.get(path).json()["days"]) == 1
    assert client.delete(path).status_code == 200
    assert client.get(path).status_code == 404
    assert client.get("/api/itineraries").json() == []


def test_another_account_cannot_modify_a_trip(client):
    signup(client)
    trip = client.post("/api/itineraries", json={"title": "Private trip"}).json()
    path = f"/api/itineraries/{trip['itinerary_id']}"
    client.post("/api/auth/logout")
    signup(client, name="ada")
    assert client.get("/api/itineraries").json() == []
    assert client.get(path).status_code == 404
    assert client.put(path, json={"title": "Another trip"}).status_code == 404
    assert client.delete(path).status_code == 404


def test_trip_loading_uses_three_selects(client):
    user = signup(client).json()["user"]
    days = [{"day_number": n, "activities": [{"title": f"Stop {n}"}]} for n in range(1, 8)]
    trip = client.post("/api/itineraries", json={"days": days}).json()
    statements = []
    conn = database.get_conn()
    try:
        conn.set_trace_callback(statements.append)
        result = server._fetch_full_itinerary(conn, trip["itinerary_id"], user["user_id"])
    finally:
        conn.close()
    assert result == trip
    assert len([s for s in statements if s.lstrip().upper().startswith("SELECT")]) == 3


def test_chat_with_local_model_response(client, monkeypatch):
    signup(client)
    content = ('{"reply":"Ready","action":"create","itinerary":{"days":[{"day_number":1,'
               '"activities":[{"title":"Walk","estimated_cost":"2.50"}]}]}}')
    message = SimpleNamespace(content=content)
    create = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=message)]))
    chat = SimpleNamespace(completions=SimpleNamespace(create=create))
    monkeypatch.setattr(llm_service, "_client", SimpleNamespace(chat=chat))
    result = client.post("/api/chat", json={"preferences": {"destination": "Izmir"}})
    assert result.status_code == 200, result.text
    itinerary = result.json()["itinerary"]
    assert itinerary["destination"] == "Izmir"
    assert itinerary["days"][0]["activities"][0]["estimated_cost"] == 2.5
    create.assert_awaited_once()
