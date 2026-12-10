"""Pydantic models: the shapes of API requests/responses and tool inputs."""

from typing import Literal

from pydantic import BaseModel, Field

TicketType = Literal["service", "compliance", "warranty_claim"]


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)
    user_name: str = Field(default="Technician", max_length=80)


class SessionRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    user_name: str = Field(default="Technician", max_length=80)


class PendingAction(BaseModel):
    action_id: str
    tool: str
    summary: str
    payload: dict


class ChatResponse(BaseModel):
    transcript: str
    reply: str
    pending_action: PendingAction | None = None
    executed: dict | None = None


class VisitInput(BaseModel):
    site: str
    asset: str = ""
    serial_no: str = ""
    technician: str
    work_done: str
    parts_replaced: str = ""


class TicketInput(BaseModel):
    site: str
    asset: str = ""
    serial_no: str = ""
    issue: str
    ticket_type: TicketType = "service"
