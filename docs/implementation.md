# VoiceOps Implementation Details

## 1. Database schema (SQLite, `app/db.py`)

| Table | Purpose | Key columns |
|-------|---------|-------------|
| `sites` | Reference data | `site_id`, `name`, `aliases` (JSON), `amc_tier` gold/silver/none, `amc_valid_until` |
| `assets` | Reference data | `asset_id`, `site_id`, `label`, `serial_no` (unique), `aliases`, `warranty_until` |
| `visits` | Confirmed visit logs | `visit_id` (VS-0001), `site_id`, `asset_id`, `technician`, `work_done`, `parts_replaced` |
| `tickets` | Confirmed tickets | `ticket_id` (TK/CP/WC-0001), `ticket_type`, `severity`, `coverage`, `sla_hours`, `due_by`, `escalated`, `status` |
| `pending_actions` | Proposed writes awaiting confirmation | `action_id`, `session_id`, `tool`, `payload` (JSON), `summary`, `status` |
| `audit_log` | Every check, proposal, confirmation, cancellation, block | `ts`, `actor`, `event`, `tool`, `transcript`, `payload`, `result`, `sop_chunk_ids` |

`audit_log` has `BEFORE UPDATE` / `BEFORE DELETE` triggers that abort, so it is append-only.

Seed dates are **relative to today** (`warranty_days_left`, `amc_days_left` in
`seed_data/sites_assets.json`), so the demo behaves the same on any day.

### Demo data

| Site | AMC | Asset | Serial | Coverage today |
|------|-----|-------|--------|----------------|
| SITE-402 Pune | Gold | Main Pump A | SN-8821 | AMC Gold |
| ANDHERI-DEPOT Mumbai | Gold | Inverter #14 | SN-5514 | AMC Gold |
| ANDHERI-DEPOT Mumbai | Gold | Inverter #15 | SN-5515 | Warranty |
| SITE-108 Nashik | Silver | Combiner Box 3 | SN-1083 | AMC Silver |
| SITE-215 Lucknow | Silver (expired) | Chiller Unit 1 | SN-2151 | Chargeable |

## 2. SOPs (`seed_data/sops/`)

| File | Rule |
|------|------|
| `01_warranty_and_amc_sla.md` | Coverage order (warranty → AMC → chargeable), SLA table, warranty-claim rule |
| `02_critical_fault_escalation.md` | Critical/high keywords (English + Hindi), supervisor escalation |
| `03_post_visit_logging_rules.md` | Mandatory visit fields, serial check, ask-one-field rule, confirmation |
| `04_duplicate_ticket_prevention.md` | No second open ticket for an asset within 24 h (compliance exempt) |

SLA hours (from SOP-01, coded in `tools.SLA_HOURS`):

| Severity | Warranty | AMC Gold | AMC Silver | Chargeable |
|----------|----------|----------|------------|------------|
| critical | 8 | 4 | 8 | 24 |
| high | 24 | 8 | 24 | 48 |
| normal | 48 | 24 | 48 | 72 |

To change a rule: edit the SOP markdown **and** the matching constant/check in `tools.py`,
then add a test in `tests/test_policy.py`.

## 3. Tool contracts (given to Gemini, `app/tools.py`)

### `check_policy_and_eligibility` — read-only
Input: `site` (required), `asset`, `serial_no`, `issue`, `action` ("ticket" | "visit").
Output:
```json
{
  "allowed": true,
  "missing_fields": [],
  "blocked_reasons": [],
  "site":  {"site_id": "ANDHERI-DEPOT", "name": "Andheri Depot", "city": "Mumbai", "amc_tier": "gold"},
  "asset": {"asset_id": "INV-14", "label": "Inverter #14", "model": "...", "serial_no": "SN-5514"},
  "severity": "critical", "coverage": "amc_gold", "sla_hours": 4,
  "escalate_to_supervisor": true,
  "sop_refs": [{"chunk_id": "02_critical_fault_escalation#2", "section": "..."}]
}
```

### `log_field_visit` — proposes a write
Input: `site`, `work_done` (required); `asset` or `serial_no`; `parts_replaced`; `technician`
(defaults to the logged-in name).

### `create_service_or_compliance_ticket` — proposes a write
Input: `site`, `issue` (required); `asset` or `serial_no`; `ticket_type`
("service" | "compliance" | "warranty_claim").

Both write tools return one of:
```json
{"status": "awaiting_confirmation", "action_id": "a1b2c3", "summary": "Create service ticket ...", "policy": {...}}
{"status": "blocked", "policy": {"blocked_reasons": ["..."], "missing_fields": ["..."]}}
{"status": "invalid", "errors": [...]}
```

There is **no** confirm tool. Confirmation is handled outside the LLM.

## 4. HTTP API (`app/main.py`)

| Method | Path | Body | Returns |
|--------|------|------|---------|
| GET | `/` | – | Web app |
| GET | `/healthz` | – | `{"status":"ok"}` |
| POST | `/api/chat` | `{session_id, text, user_name}` | `ChatResponse` |
| POST | `/api/voice` | multipart: `audio` (WAV), `session_id`, `user_name` | `ChatResponse` |
| POST | `/api/actions/{id}/confirm` | `{session_id, user_name}` | `{status, record_id, message}` |
| POST | `/api/actions/{id}/cancel` | `{session_id, user_name}` | `{status, message}` |
| GET | `/api/audit?limit=50` | – | Latest audit rows |
| GET | `/api/stats` | – | KPI counts |

`ChatResponse = {transcript, reply, pending_action | null, executed | null}`.
Interactive docs: `http://localhost:8000/docs`.

## 5. Confirmation phrases
Short messages (≤ 6 words) containing: confirm, yes, haan, ha, ji, ok, theek, kar do, done,
proceed, हाँ, ठीक … count as confirm. no, nahi, mat, ruko, cancel, stop count as cancel
(cancel wins if both appear). Longer sentences go to the agent so new information is never
mistaken for a "yes". Lists live in `tools.CONFIRM_WORDS` / `CANCEL_WORDS`.

## 6. Demo script (≈ 90 seconds)
1. "Andheri depot ka inspection ho gaya, inverter 14 mein overheating issue hai, ticket raise kar do."
   → card: AMC Gold, 4h SLA, critical escalation. Say "haan, confirm" → `TK-0001`.
2. Same sentence again → blocked by SOP-04, agent names `TK-0001`.
3. "Site 402 pump seal replaced" → agent asks only for the missing detail if needed;
   add "serial SN-5514" → blocked: serial belongs to Andheri.
4. Open the **Audit** tab → click rows to show transcript, payload, SOP chunk IDs.

## 7. Tests (`tests/`)
Tests use a temporary SQLite file, a fake SOP search, and a fake agent — no Gemini calls, no API key and no
model download, so CI is fast and free. `uv run pytest -q`.

## 8. Gemini model
Default `gemini-3.5-flash`. Only Gemini 3.5 or newer is allowed (`config.check_gemini_model`,
minimum in `MIN_GEMINI_VERSION`). See `docs/ai-studio-setup.md`.

## 9. Adding a new tool
1. Write the function inside `make_agent_tools()` with type hints and a docstring (Gemini reads it).
2. If it writes data, use `_propose()` so it goes through the confirmation gate, and add the
   execution branch to `execute_pending()`.
3. Add it to the returned list, add tests, update this document.
