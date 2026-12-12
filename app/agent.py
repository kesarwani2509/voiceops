"""Gemini agent: understands the user, calls tools, replies in short voice-friendly text.

Gemini is called through Google AI Studio with an API key (GEMINI_API_KEY).
The SDK calls our Python tool functions automatically (automatic function calling).
"""

import time
from collections.abc import Callable

from google import genai
from google.genai import errors, types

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


class QuotaExceededError(RuntimeError):
    """Every allowed Gemini model has hit its request limit (HTTP 429)."""


BLOCK_SECONDS = 3600  # after a 429, skip that model for an hour
_blocked_until: dict[str, float] = {}


def call_with_fallback[T](call: Callable[[str], T]) -> T:
    """Run call(model) with the main model; on a 429 quota error, try the next model.

    Free-tier quota is counted per model, so a second model has its own allowance.
    """
    for model in settings.model_chain():
        if _blocked_until.get(model, 0) > time.time():
            continue
        try:
            return call(model)
        except errors.APIError as e:
            if e.code != 429:
                raise
            _blocked_until[model] = time.time() + BLOCK_SECONDS
    raise QuotaExceededError(
        "Gemini request limit reached for all configured models. "
        "Wait and try again, enable billing, or use an API key from another project."
    )


_client: genai.Client | None = None


def get_client() -> genai.Client:
    global _client
    if not settings.gemini_api_key:
        raise AgentNotConfiguredError("Set GEMINI_API_KEY to use Gemini.")
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


class Agent:
    """Keeps one Gemini chat per session in memory (fine for a single server instance)."""

    def __init__(self) -> None:
        self._chats: dict[str, tuple[str, genai.chats.Chat]] = {}
        self._contexts: dict[str, tools.SessionContext] = {}
        self._notes: dict[str, list[str]] = {}

    def add_note(self, session_id: str, note: str) -> None:
        """Tell the agent about something that happened outside it (e.g. a confirmation)."""
        self._notes.setdefault(session_id, []).append(note)

    def reply(self, session_id: str, text: str, user_name: str) -> str:
        ctx = self._contexts.setdefault(session_id, tools.SessionContext(session_id))
        ctx.user_name, ctx.transcript = user_name, text

        notes = self._notes.pop(session_id, [])
        message = "".join(f"[System note: {n}]\n" for n in notes)
        message += f"[Speaker: {user_name}]\n{text}"

        def attempt(model: str) -> str:
            chat_model, chat = self._chats.get(session_id, (None, None))
            if chat is None or chat_model != model:
                # New chat (first turn, or switched model): carry the history over.
                history = chat.get_history(curated=True) if chat else None
                chat = get_client().chats.create(
                    model=model,
                    history=history,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        tools=tools.make_agent_tools(ctx),
                        # Gemini 3.x: keep the default temperature.
                    ),
                )
                self._chats[session_id] = (model, chat)
            return (chat.send_message(message).text or "").strip()

        return call_with_fallback(attempt) or "Sorry, please say that again."


agent = Agent()
