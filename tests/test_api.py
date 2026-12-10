from fastapi.testclient import TestClient

from app import main, tools


def fake_agent_reply(session_id, text, user_name):
    """Stands in for Gemini: proposes a ticket like the real agent would."""
    ctx = tools.SessionContext(session_id, user_name, text)
    _, _, create_ticket = tools.make_agent_tools(ctx)
    result = create_ticket(site="Andheri depot", asset="inverter 14", issue="overheating")
    if result["status"] == "blocked":
        return " ".join(result["policy"]["blocked_reasons"])
    return result["summary"] + " Confirm?"


def test_health():
    with TestClient(main.app) as client:
        assert client.get("/healthz").json() == {"status": "ok"}


def test_write_needs_confirmation_then_saves(monkeypatch):
    monkeypatch.setattr(main.agent, "reply", fake_agent_reply)
    with TestClient(main.app) as client:
        body = {"session_id": "s1", "text": "Andheri inverter 14 overheating", "user_name": "R"}
        first = client.post("/api/chat", json=body).json()
        assert first["pending_action"] is not None
        assert first["executed"] is None  # nothing saved yet

        second = client.post("/api/chat", json={**body, "text": "haan kar do"}).json()
        assert second["executed"]["status"] == "done"
        assert second["executed"]["record_id"] == "TK-0001"
        assert second["pending_action"] is None

        # SOP-04: a second ticket for the same asset is blocked
        third = client.post("/api/chat", json=body).json()
        assert third["pending_action"] is None

        events = [row["event"] for row in client.get("/api/audit").json()]
        assert "action_confirmed" in events and "action_blocked" in events


def test_cancel_by_tap(monkeypatch):
    monkeypatch.setattr(main.agent, "reply", fake_agent_reply)
    with TestClient(main.app) as client:
        res = client.post("/api/chat", json={"session_id": "s2", "text": "ticket"}).json()
        action_id = res["pending_action"]["action_id"]
        out = client.post(f"/api/actions/{action_id}/cancel", json={"session_id": "s2"}).json()
        assert out["status"] == "cancelled"


def test_audit_log_is_append_only():
    import sqlite3

    import pytest

    from app.db import get_conn, write_audit

    with get_conn() as conn:
        write_audit(conn, session_id="x", actor="t", event="test")
    with pytest.raises(sqlite3.IntegrityError), get_conn() as conn:
        conn.execute("DELETE FROM audit_log")
