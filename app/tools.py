"""The three agent tools and the policy rules behind them.

Read tool (runs automatically):
    check_policy_and_eligibility

Write tools (NEVER write directly - they only create a pending action):
    log_field_visit
    create_service_or_compliance_ticket

A pending action is executed only by execute_pending(), which is called by the API when the
human confirms by voice ("haan", "confirm") or by tapping Confirm. The LLM cannot call it.
"""

import json
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import ValidationError

from app import sop_store
from app.db import get_conn, next_id, now, now_iso, rows, write_audit
from app.schemas import TicketInput, VisitInput

# ---------------------------------------------------------------- policy rules (SOP-01, SOP-02)

SLA_HOURS = {
    "critical": {"warranty": 8, "amc_gold": 4, "amc_silver": 8, "chargeable": 24},
    "high": {"warranty": 24, "amc_gold": 8, "amc_silver": 24, "chargeable": 48},
    "normal": {"warranty": 48, "amc_gold": 24, "amc_silver": 48, "chargeable": 72},
}
CRITICAL_WORDS = (
    "fire", "smoke", "burn", "spark", "overheat", "short circuit", "shock", "gas leak",
    "water leak", "leak", "flood", "explosion", "aag", "dhuan", "garam ho",
)  # fmt: skip
HIGH_WORDS = (
    "not working", "stopped", "breakdown", "tripped", "failed", "failure", "band ho", "kharab",
)  # fmt: skip

CONFIRM_WORDS = (
    "confirm", "yes", "haan", "han", "ha", "haa", "ji", "ok", "okay", "theek", "thik",
    "kar do", "karo", "done", "proceed", "हाँ", "हां", "ठीक", "कर दो",
)  # fmt: skip
CANCEL_WORDS = (
    "cancel", "no", "nahi", "nahin", "mat", "ruko", "stop", "रुको", "नहीं", "मत",
)  # fmt: skip


def severity_of(issue: str) -> str:
    text = issue.lower()
    if any(w in text for w in CRITICAL_WORDS):
        return "critical"
    if any(w in text for w in HIGH_WORDS):
        return "high"
    return "normal"


def coverage_of(site: dict, asset: dict, today: date | None = None) -> str:
    today_s = (today or date.today()).isoformat()
    if asset["warranty_until"] >= today_s:
        return "warranty"
    if site["amc_tier"] != "none" and (site["amc_valid_until"] or "") >= today_s:
        return f"amc_{site['amc_tier']}"
    return "chargeable"


def _words(text: str) -> list[str]:
    return re.findall(r"[\w\u0900-\u097F]+", text.lower())


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    padded = " " + " ".join(_words(text)) + " "
    return any(f" {p} " in padded for p in phrases)


def is_confirmation(text: str) -> bool:
    """Short replies like 'haan kar do' or 'yes confirm'. Long sentences go to the agent."""
    return len(_words(text)) <= 6 and _has_phrase(text, CONFIRM_WORDS) and not is_cancellation(text)


def is_cancellation(text: str) -> bool:
    return len(_words(text)) <= 6 and _has_phrase(text, CANCEL_WORDS)


# ---------------------------------------------------------------- lookups


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _best_match(query: str, records: list[dict], id_key: str, name_keys: list[str]) -> dict | None:
    """Exact match on id/name/alias first, then the longest alias contained in the query."""
    q = _norm(query)
    if not q:
        return None
    best, best_len = None, 0
    for r in records:
        names = [r[id_key], *(r[k] for k in name_keys), *json.loads(r["aliases"])]
        for name in map(_norm, names):
            if name == q:
                return r
            if name and name in q and len(name) > best_len:
                best, best_len = r, len(name)
    return best


def find_site(conn: sqlite3.Connection, text: str) -> dict | None:
    return _best_match(text, rows(conn.execute("SELECT * FROM sites")), "site_id", ["name"])


def find_asset(conn: sqlite3.Connection, text: str, site_id: str | None) -> dict | None:
    sql, args = "SELECT * FROM assets", ()
    if site_id:
        sql, args = "SELECT * FROM assets WHERE site_id = ?", (site_id,)
    return _best_match(text, rows(conn.execute(sql, args)), "asset_id", ["label"])


def find_by_serial(conn: sqlite3.Connection, serial: str) -> dict | None:
    for a in rows(conn.execute("SELECT * FROM assets")):
        if _norm(a["serial_no"]) == _norm(serial):
            return a
    return None


def open_ticket_last_24h(conn: sqlite3.Connection, asset_id: str) -> str | None:
    since = (now() - timedelta(hours=24)).isoformat(timespec="seconds")
    row = conn.execute(
        """SELECT ticket_id FROM tickets WHERE asset_id = ? AND status = 'open'
           AND ticket_type != 'compliance' AND created_at >= ? ORDER BY created_at DESC""",
        (asset_id, since),
    ).fetchone()
    return row["ticket_id"] if row else None


# ---------------------------------------------------------------- the policy engine


def evaluate_policy(
    conn: sqlite3.Connection,
    site: str,
    asset: str = "",
    serial_no: str = "",
    issue: str = "",
    action: str = "ticket",
    ticket_type: str = "service",
) -> dict:
    """Apply SOP-01..04 and return a plain dict the agent (and the audit log) can read."""
    result: dict = {"allowed": False, "missing_fields": [], "blocked_reasons": []}

    site_row = find_site(conn, site) if site else None
    if not site:
        result["missing_fields"].append("site")
    elif not site_row:
        result["blocked_reasons"].append(f"Site '{site}' not found. Ask for the site ID again.")

    asset_row = None
    if serial_no:
        asset_row = find_by_serial(conn, serial_no)
        if not asset_row:
            result["blocked_reasons"].append(f"Serial '{serial_no}' is not on record.")
        elif site_row and asset_row["site_id"] != site_row["site_id"]:
            result["blocked_reasons"].append(
                f"Serial {asset_row['serial_no']} belongs to {asset_row['site_id']}, "
                f"not {site_row['site_id']}."
            )
        elif asset and find_asset(conn, asset, asset_row["site_id"]) not in (None, asset_row):
            result["blocked_reasons"].append(
                f"Serial {asset_row['serial_no']} is {asset_row['label']}, not '{asset}'."
            )
    elif asset and site_row:
        asset_row = find_asset(conn, asset, site_row["site_id"])
        if not asset_row:
            result["blocked_reasons"].append(f"Asset '{asset}' not found at {site_row['name']}.")
    elif not asset:
        result["missing_fields"].append("asset or serial_no")

    if action == "ticket" and not issue:
        result["missing_fields"].append("issue")

    if site_row:
        result["site"] = {k: site_row[k] for k in ("site_id", "name", "city", "amc_tier")}
    if asset_row:
        result["asset"] = {k: asset_row[k] for k in ("asset_id", "label", "model", "serial_no")}

    if site_row and asset_row and not result["blocked_reasons"]:
        severity = severity_of(issue)
        coverage = coverage_of(site_row, asset_row)
        result.update(
            severity=severity,
            coverage=coverage,
            sla_hours=SLA_HOURS[severity][coverage],
            escalate_to_supervisor=severity == "critical",
        )
        if action == "ticket" and ticket_type != "compliance":
            duplicate = open_ticket_last_24h(conn, asset_row["asset_id"])
            if duplicate:
                result["blocked_reasons"].append(
                    f"Open ticket {duplicate} already exists for this asset (SOP-04)."
                )
        if ticket_type == "warranty_claim" and coverage != "warranty":
            result["blocked_reasons"].append(
                "Warranty has expired, so a warranty claim is not allowed. "
                "Raise a service ticket instead (SOP-01)."
            )

    chunks = sop_store.search(f"{action} {ticket_type} {issue} {result.get('coverage', '')}")
    result["sop_refs"] = [{"chunk_id": c["chunk_id"], "section": c["section"]} for c in chunks]
    result["allowed"] = not result["missing_fields"] and not result["blocked_reasons"]
    return result


# ---------------------------------------------------------------- pending actions


def get_pending(session_id: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM pending_actions WHERE session_id = ? AND status = 'pending' "
            "ORDER BY created_at DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    action = dict(row)
    action["payload"] = json.loads(action["payload"])
    return action


def _propose(ctx: "SessionContext", tool: str, payload: dict, policy: dict, summary: str) -> dict:
    action_id = uuid.uuid4().hex[:12]
    with get_conn() as conn:
        # Only one pending action per session: a new proposal replaces the old one.
        conn.execute(
            "UPDATE pending_actions SET status = 'cancelled' "
            "WHERE session_id = ? AND status = 'pending'",
            (ctx.session_id,),
        )
        conn.execute(
            "INSERT INTO pending_actions VALUES (?, ?, ?, ?, ?, 'pending', ?)",
            (action_id, ctx.session_id, tool, json.dumps(payload), summary, now_iso()),
        )
        write_audit(
            conn,
            session_id=ctx.session_id,
            actor="agent",
            event="action_proposed",
            tool=tool,
            transcript=ctx.transcript,
            payload=payload,
            result=policy,
            sop_chunk_ids=[r["chunk_id"] for r in policy["sop_refs"]],
        )
    return {
        "status": "awaiting_confirmation",
        "action_id": action_id,
        "summary": summary,
        "policy": policy,
        "instruction": "Read the summary back and ask the user to confirm. Nothing is saved yet.",
    }


def _blocked(ctx: "SessionContext", tool: str, payload: dict, policy: dict) -> dict:
    with get_conn() as conn:
        write_audit(
            conn,
            session_id=ctx.session_id,
            actor="agent",
            event="action_blocked",
            tool=tool,
            transcript=ctx.transcript,
            payload=payload,
            result=policy,
            sop_chunk_ids=[r["chunk_id"] for r in policy["sop_refs"]],
        )
    return {"status": "blocked", "policy": policy}


def _coverage_text(policy: dict) -> str:
    names = {"warranty": "Warranty", "amc_gold": "AMC Gold", "amc_silver": "AMC Silver"}
    text = f"{names.get(policy['coverage'], 'Chargeable')}, {policy['sla_hours']}h SLA"
    if policy["escalate_to_supervisor"]:
        text += ", CRITICAL - supervisor escalation"
    return text


def execute_pending(action_id: str, session_id: str, actor: str, transcript: str) -> dict:
    """Run a confirmed action. Policy is checked again, because data may have changed."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM pending_actions WHERE action_id = ? AND session_id = ?",
            (action_id, session_id),
        ).fetchone()
        if not row or row["status"] != "pending":
            return {"status": "error", "message": "There is no pending action to confirm."}
        payload = json.loads(row["payload"])
        is_ticket = row["tool"] == "create_service_or_compliance_ticket"
        policy = evaluate_policy(
            conn,
            site=payload["site"],
            asset=payload.get("asset", ""),
            serial_no=payload.get("serial_no", ""),
            issue=payload.get("issue", ""),
            action="ticket" if is_ticket else "visit",
            ticket_type=payload.get("ticket_type", "service"),
        )
        audit = {"session_id": session_id, "actor": actor, "tool": row["tool"], "payload": payload}
        if not policy["allowed"]:
            conn.execute(
                "UPDATE pending_actions SET status = 'blocked' WHERE action_id = ?", (action_id,)
            )
            write_audit(conn, event="action_blocked", transcript=transcript, result=policy, **audit)
            return {"status": "blocked", "message": " ".join(policy["blocked_reasons"])}

        site_id, asset_id = policy["site"]["site_id"], policy["asset"]["asset_id"]
        if is_ticket:
            prefix = {"service": "TK", "compliance": "CP", "warranty_claim": "WC"}
            ticket_type = payload.get("ticket_type", "service")
            record_id = next_id(conn, "tickets", "ticket_id", prefix[ticket_type])
            due_by = (now() + timedelta(hours=policy["sla_hours"])).isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)",
                (
                    record_id, site_id, asset_id, ticket_type, policy["severity"],
                    policy["coverage"], policy["sla_hours"], due_by,
                    int(policy["escalate_to_supervisor"]), payload["issue"], actor, now_iso(),
                ),
            )  # fmt: skip
            message = f"Ticket {record_id} created. {_coverage_text(policy)}."
        else:
            record_id = next_id(conn, "visits", "visit_id", "VS")
            conn.execute(
                "INSERT INTO visits VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    record_id, site_id, asset_id, payload["technician"], payload["work_done"],
                    payload.get("parts_replaced", ""), now_iso(),
                ),
            )  # fmt: skip
            message = f"Visit {record_id} logged for {policy['asset']['label']}."

        conn.execute(
            "UPDATE pending_actions SET status = 'confirmed' WHERE action_id = ?", (action_id,)
        )
        result = {"status": "done", "record_id": record_id, "message": message}
        write_audit(
            conn,
            event="action_confirmed",
            transcript=transcript,
            result=result,
            sop_chunk_ids=[r["chunk_id"] for r in policy["sop_refs"]],
            **audit,
        )
    return result


def cancel_pending(action_id: str, session_id: str, actor: str, transcript: str) -> dict:
    with get_conn() as conn:
        updated = conn.execute(
            "UPDATE pending_actions SET status = 'cancelled' "
            "WHERE action_id = ? AND session_id = ? AND status = 'pending'",
            (action_id, session_id),
        ).rowcount
        if updated:
            write_audit(
                conn,
                session_id=session_id,
                actor=actor,
                event="action_cancelled",
                transcript=transcript,
                payload={"action_id": action_id},
            )
    if not updated:
        return {"status": "error", "message": "There is no pending action to cancel."}
    return {"status": "cancelled", "message": "Cancelled. Nothing was saved."}


# ---------------------------------------------------------------- tools given to Gemini


@dataclass
class SessionContext:
    """Per-conversation info the tools need but the LLM should not control."""

    session_id: str
    user_name: str = "Technician"
    transcript: str = ""


def make_agent_tools(ctx: SessionContext) -> list:
    """Build the three tool functions for one session. Gemini reads their docstrings."""

    def check_policy_and_eligibility(
        site: str, asset: str = "", serial_no: str = "", issue: str = "", action: str = "ticket"
    ) -> dict:
        """Check SOP, warranty, AMC, SLA and duplicate rules. Read-only, safe to call anytime.

        Args:
            site: Site ID or spoken site name, e.g. "402" or "Andheri depot".
            asset: Asset name, e.g. "inverter 14" or "main pump". Optional if serial_no is given.
            serial_no: Serial number if spoken, e.g. "SN-8821".
            issue: The fault or work described by the user.
            action: "ticket" or "visit".
        """
        with get_conn() as conn:
            policy = evaluate_policy(conn, site, asset, serial_no, issue, action)
            write_audit(
                conn,
                session_id=ctx.session_id,
                actor="agent",
                event="policy_check",
                tool="check_policy_and_eligibility",
                transcript=ctx.transcript,
                payload={"site": site, "asset": asset, "serial_no": serial_no, "issue": issue},
                result=policy,
                sop_chunk_ids=[r["chunk_id"] for r in policy["sop_refs"]],
            )
        return policy

    def log_field_visit(
        site: str,
        work_done: str,
        asset: str = "",
        serial_no: str = "",
        parts_replaced: str = "",
        technician: str = "",
    ) -> dict:
        """Propose logging a completed field visit. Does NOT save: the user must confirm first.

        Args:
            site: Site ID or spoken site name.
            work_done: What the technician did, e.g. "replaced pump seal".
            asset: Asset name. Optional if serial_no is given.
            serial_no: Serial number if spoken.
            parts_replaced: Parts changed, e.g. "pump seal". Empty if none.
            technician: Technician name. Leave empty to use the logged-in user.
        """
        tool = "log_field_visit"
        try:
            data = VisitInput(
                site=site,
                asset=asset,
                serial_no=serial_no,
                technician=technician or ctx.user_name,
                work_done=work_done,
                parts_replaced=parts_replaced,
            )
        except ValidationError as e:
            return {"status": "invalid", "errors": e.errors(include_url=False)}
        payload = data.model_dump()
        with get_conn() as conn:
            policy = evaluate_policy(conn, data.site, data.asset, data.serial_no, "", "visit")
        if not data.work_done.strip():
            policy["missing_fields"].append("work_done")
            policy["allowed"] = False
        if not policy["allowed"]:
            return _blocked(ctx, tool, payload, policy)
        summary = (
            f"Log visit at {policy['site']['name']} - {policy['asset']['label']}: "
            f"{data.work_done}"
            + (f" (parts: {data.parts_replaced})" if data.parts_replaced else "")
            + f". Technician: {data.technician}."
        )
        return _propose(ctx, tool, payload, policy, summary)

    def create_service_or_compliance_ticket(
        site: str, issue: str, asset: str = "", serial_no: str = "", ticket_type: str = "service"
    ) -> dict:
        """Propose a ticket. Does NOT save: the user must confirm first.

        Args:
            site: Site ID or spoken site name.
            issue: The fault or compliance finding, e.g. "overheating".
            asset: Asset name. Optional if serial_no is given.
            serial_no: Serial number if spoken.
            ticket_type: "service", "compliance" or "warranty_claim".
        """
        tool = "create_service_or_compliance_ticket"
        try:
            data = TicketInput(
                site=site, asset=asset, serial_no=serial_no, issue=issue, ticket_type=ticket_type
            )
        except ValidationError as e:
            return {"status": "invalid", "errors": e.errors(include_url=False)}
        payload = data.model_dump()
        with get_conn() as conn:
            policy = evaluate_policy(
                conn, data.site, data.asset, data.serial_no, data.issue, "ticket", data.ticket_type
            )
        if not policy["allowed"]:
            return _blocked(ctx, tool, payload, policy)
        label = data.ticket_type.replace("_", " ")
        summary = (
            f"Create {label} ticket at {policy['site']['name']} - {policy['asset']['label']}: "
            f"{data.issue}. {_coverage_text(policy)}."
        )
        return _propose(ctx, tool, payload, policy, summary)

    return [check_policy_and_eligibility, log_field_visit, create_service_or_compliance_ticket]
