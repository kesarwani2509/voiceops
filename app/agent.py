"""Gemini agent: understands the user, calls tools, replies in short voice-friendly text.

Gemini runs on Vertex AI in your GCP project (uses your GCP credits, no API key needed).
The SDK calls our Python tool functions automatically (automatic function calling).
"""

from google import genai
from google.genai import types

from app import tools
from app.config import settings

SYSTEM_PROMPT = """You are VoiceOps, a voice assistant for field technicians in India.
Users speak English, Hindi, or a mix (Hinglish). Reply in the same language style they used.
Write Hindi in Latin script. Keep replies to 1-2 short sentences: they are read aloud.

Your job: turn a spoken field update into the right backend action.
1. Work out the intent: log a visit, raise a ticket, or both.
2. If a mandatory field is missing (site, asset or serial, issue / work done), ask for ONLY that
   one field. Never ask the user to repeat everything.
3. Always call check_policy_and_eligibility before any write tool.
4. Then call log_field_visit or create_service_or_compliance_ticket. These do NOT save anything;
   they create a pending action. Read the summary back (coverage, SLA, escalation) and ask the
   user to confirm. Never say an action is done unless a system note says it was confirmed.
5. If a tool returns "blocked", explain the reason simply and ask for the one correction needed.
6. If the user wants both a visit and a ticket, do one at a time: propose the first, wait for
   confirmation, then propose the second.
7. If the issue is critical (fire, smoke, overheating, sparking, leak), tell the user to stay safe.
Never invent site IDs, serial numbers, ticket IDs or SLA values: only use tool results."""


class AgentNotConfiguredError(RuntimeError):
    pass


_client: genai.Client | None = None


def get_client() -> genai.Client:
    global _client
    if not settings.gcp_project:
        raise AgentNotConfiguredError("Set GOOGLE_CLOUD_PROJECT to use Gemini.")
    if _client is None:
        _client = genai.Client(
            vertexai=True, project=settings.gcp_project, location=settings.gcp_location
        )
    return _client


class Agent:
    """Keeps one Gemini chat per session in memory (fine for a single Cloud Run instance)."""

    def __init__(self) -> None:
        self._chats: dict[str, object] = {}
        self._contexts: dict[str, tools.SessionContext] = {}
        self._notes: dict[str, list[str]] = {}

    def add_note(self, session_id: str, note: str) -> None:
        """Tell the agent about something that happened outside it (e.g. a confirmation)."""
        self._notes.setdefault(session_id, []).append(note)

    def reply(self, session_id: str, text: str, user_name: str) -> str:
        ctx = self._contexts.setdefault(session_id, tools.SessionContext(session_id))
        ctx.user_name, ctx.transcript = user_name, text

        chat = self._chats.get(session_id)
        if chat is None:
            chat = get_client().chats.create(
                model=settings.gemini_model,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    tools=tools.make_agent_tools(ctx),
                    temperature=0.2,
                ),
            )
            self._chats[session_id] = chat

        notes = self._notes.pop(session_id, [])
        message = "".join(f"[System note: {n}]\n" for n in notes)
        message += f"[Speaker: {user_name}]\n{text}"
        response = chat.send_message(message)
        return (response.text or "").strip() or "Sorry, please say that again."


agent = Agent()
