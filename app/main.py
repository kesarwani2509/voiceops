"""FastAPI app: HTTP endpoints, static UI, and the confirmation gate.

Run locally:  uv run --env-file .env uvicorn app.main:app --reload
"""

import json
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.genai import errors

from app import tools, voice
from app.agent import AgentNotConfiguredError, QuotaExceededError, agent
from app.config import settings
from app.db import get_conn, rows
from app.schemas import ChatRequest, ChatResponse, PendingAction, SessionRequest
from app.seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI):
    seed()  # creates tables and (re)loads sites/assets; tickets and audit are kept
    yield


app = FastAPI(title="VoiceOps", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=settings.static_dir), name="static")


def _pending_model(session_id: str) -> PendingAction | None:
    p = tools.get_pending(session_id)
    if not p:
        return None
    return PendingAction(
        action_id=p["action_id"], tool=p["tool"], summary=p["summary"], payload=p["payload"]
    )


def handle_turn(session_id: str, text: str, user_name: str) -> ChatResponse:
    """The confirmation gate lives here, in code - not in the LLM prompt.

    If something is waiting for confirmation and the user says a short "yes"/"haan",
    we execute it directly. The LLM has no tool that can confirm or save anything.
    """
    pending = tools.get_pending(session_id)
    executed = None
    if pending and tools.is_confirmation(text):
        executed = tools.execute_pending(pending["action_id"], session_id, user_name, text)
        reply = executed["message"]
        agent.add_note(session_id, f"The user confirmed. Result: {reply}")
    elif pending and tools.is_cancellation(text):
        executed = tools.cancel_pending(pending["action_id"], session_id, user_name, text)
        reply = executed["message"]
        agent.add_note(session_id, "The user cancelled the pending action. Nothing was saved.")
    else:
        try:
            reply = agent.reply(session_id, text, user_name)
        except AgentNotConfiguredError:
            reply = "Gemini is not configured. Set GEMINI_API_KEY in your .env file."
        except QuotaExceededError as e:
            reply = str(e)
        except errors.APIError as e:
            reply = f"Gemini returned an error ({e.code}). Please try again in a moment."
    return ChatResponse(
        transcript=text, reply=reply, pending_action=_pending_model(session_id), executed=executed
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(settings.static_dir / "index.html")


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    return handle_turn(req.session_id, req.text.strip(), req.user_name)


@app.post("/api/voice", response_model=ChatResponse)
def voice_turn(
    audio: Annotated[UploadFile, File()],
    session_id: Annotated[str, Form()],
    user_name: Annotated[str, Form()] = "Technician",
) -> ChatResponse:
    try:
        text = voice.transcribe(audio.file.read(), audio.content_type or "audio/wav")
    except AgentNotConfiguredError as e:
        raise HTTPException(503, str(e)) from e
    except QuotaExceededError as e:
        raise HTTPException(429, str(e)) from e
    except errors.APIError as e:
        raise HTTPException(502, f"Gemini returned an error ({e.code}).") from e
    except ValueError as e:
        raise HTTPException(413, str(e)) from e
    if not text:
        return ChatResponse(transcript="", reply="I could not hear anything. Please try again.")
    return handle_turn(session_id, text, user_name)


@app.post("/api/actions/{action_id}/confirm")
def confirm(action_id: str, req: SessionRequest) -> dict:
    result = tools.execute_pending(action_id, req.session_id, req.user_name, "[tap: Confirm]")
    if result["status"] == "done":
        agent.add_note(req.session_id, f"The user confirmed by tap. Result: {result['message']}")
    return result


@app.post("/api/actions/{action_id}/cancel")
def cancel(action_id: str, req: SessionRequest) -> dict:
    result = tools.cancel_pending(action_id, req.session_id, req.user_name, "[tap: Cancel]")
    if result["status"] == "cancelled":
        agent.add_note(req.session_id, "The user cancelled by tap. Nothing was saved.")
    return result


@app.get("/api/audit")
def audit(limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        data = rows(
            conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (max(1, min(limit, 500)),)
            )
        )
    for row in data:
        for key in ("payload", "result", "sop_chunk_ids"):
            row[key] = json.loads(row[key])
    return data


@app.get("/api/stats")
def stats() -> dict:
    today = "date(ts) = date('now')"
    with get_conn() as conn:

        def count(sql: str) -> int:
            return conn.execute(sql).fetchone()[0]

        return {
            "confirmed_today": count(
                f"SELECT COUNT(*) FROM audit_log WHERE event='action_confirmed' AND {today}"
            ),
            "blocked_today": count(
                f"SELECT COUNT(*) FROM audit_log WHERE event='action_blocked' AND {today}"
            ),
            "open_tickets": count("SELECT COUNT(*) FROM tickets WHERE status='open'"),
            "escalated_open": count(
                "SELECT COUNT(*) FROM tickets WHERE status='open' AND escalated=1"
            ),
        }
