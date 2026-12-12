# VoiceOps Architecture

## What it does
A technician speaks a field update in Hindi, English or both. VoiceOps understands it, checks
company rules (SOPs), reads back what it is about to do, and saves a visit log or ticket **only
after the technician confirms**. Every step is written to an append-only audit log.

## Components

```text
Browser (static/)                      Server / Docker container (app/)
┌───────────────────────┐   HTTPS    ┌──────────────────────────────────────────────────┐
│ Mic → WAV (16 kHz)    │──────────▶ │ main.py   FastAPI endpoints + confirmation gate  │
│ Text input            │            │ voice.py  Gemini speech-to-text (Hinglish)       │
│ Pending-action card   │◀────────── │ agent.py  Gemini chat + automatic tool calling   │
│ Speech synthesis (TTS)│            │ tools.py  policy engine + 3 tools                │
│ Audit view            │            │ sop_store.py  ChromaDB (in memory) over SOPs     │
└───────────────────────┘            │ db.py     SQLite: sites, assets, visits,         │
                                     │           tickets, pending_actions, audit_log    │
                                     └──────────────┬───────────────────────────────────┘
                                                    │ HTTPS + GEMINI_API_KEY (from .env)
                                                    ▼
                                          Gemini via Google AI Studio API
```

| File | One job |
|------|---------|
| `config.py` | Read settings from environment variables |
| `db.py` | Table definitions, connection helper, audit writer |
| `seed.py` | Load sites and assets from `seed_data/sites_assets.json` |
| `sop_store.py` | Split SOP markdown into chunks, search them with ChromaDB |
| `schemas.py` | Pydantic request/response and tool-input models |
| `tools.py` | Policy rules, the three tools, pending/confirm/cancel logic |
| `agent.py` | Gemini client, system prompt, one chat per session |
| `voice.py` | Audio → transcript with Gemini |
| `main.py` | HTTP API, static files, the confirmation gate |

## Request flow (one voice turn)

1. Browser records audio, converts it to WAV, posts to `POST /api/voice`.
2. `voice.transcribe()` asks Gemini for an exact Hinglish transcript.
3. `main.handle_turn()`:
   - If an action is pending **and** the text is a short "yes / haan / confirm" → execute it
     in code. The LLM is not involved.
   - If pending **and** "no / nahi / cancel" → cancel it.
   - Otherwise → `agent.reply()`.
4. Gemini extracts intent and fields. If a field is missing it asks for that one field.
5. Gemini calls `check_policy_and_eligibility` (read-only, audited).
6. Gemini calls `log_field_visit` or `create_service_or_compliance_ticket`. These **re-run the
   policy check in code** and, if allowed, create a `pending_actions` row. Nothing is saved.
7. The response carries `pending_action`; the browser shows the card and speaks the summary.
8. The technician says "haan" or taps Confirm → `execute_pending()` checks the policy **again**
   (data may have changed), writes the visit/ticket and the `action_confirmed` audit row.

## Guardrails (enforced in code, not only in the prompt)

| Guardrail | Where |
|-----------|-------|
| Write tools cannot save; they only propose | `tools._propose` |
| Only the human can confirm (voice phrase or tap) | `main.handle_turn`, `/api/actions/{id}/confirm` |
| Policy checked before propose **and** before execute | `tools.evaluate_policy` |
| One pending action per session | `tools._propose` cancels older ones |
| Serial number must match asset and site (SOP-03) | `evaluate_policy` |
| No duplicate open ticket within 24 h (SOP-04) | `open_ticket_last_24h` |
| Warranty claim only while under warranty (SOP-01) | `evaluate_policy` |
| Audit log cannot be changed or deleted | SQLite triggers in `db.SCHEMA` |
| Gemini API key only from environment, never in code or Git | `config.py`, `agent.get_client` |

**Why rules are code and SOPs are also in ChromaDB:** numbers like SLA hours must be exact, so
they live in `tools.py`. ChromaDB retrieves the matching SOP sections so the audit log shows
*which* rule text supported each decision (`sop_chunk_ids`), and so the SOP text can be shown
to supervisors. If ChromaDB is unavailable, the rules still work.

## Running and shipping

- **Local:** `uv run --env-file .env uvicorn app.main:app --reload`.
- **Gemini:** Google AI Studio API, authenticated with `GEMINI_API_KEY`. No cloud project needed.
- **Image:** GitHub Actions builds the `Dockerfile` and publishes it to `ghcr.io` after your
  approval. Run it on any Docker host with `-e GEMINI_API_KEY=...`.
- **One instance only**, because chat sessions are kept in memory and SQLite is a local file.

## Known limits of the prototype and the upgrade path

| Prototype | Production |
|-----------|-----------|
| SQLite in `/tmp` inside the container (lost on restart) | PostgreSQL, or mount a volume for the DB file |
| Chat sessions in memory, 1 instance | Store history in Redis or the database, scale out |
| No login, name typed in UI | Add login (e.g. OAuth); role-scoped actions |
| Anyone with the URL can use it (and your Gemini quota) | Put it behind login before sharing widely |
| ChromaDB in memory, rebuilt at start | Persistent ChromaDB |
