# VoiceOps — Bilingual Voice-to-Action Field & Compliance Agent

A technician speaks a field update in Hindi, English or Hinglish. VoiceOps (Gemini via Google AI Studio)
extracts the details, checks SOP / warranty / SLA rules, reads back the action, and saves the
visit log or ticket **only after the technician confirms**. Every step goes to an append-only
audit log.

> Team VoiceOps · PS 02 — Voice-Driven Agentic Workflow Automation

## Quick start (local)

You need [uv](https://docs.astral.sh/uv/) and a free Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey). The default model is
`gemini-3.5-flash`; only Gemini 3.5 or newer is accepted.
uv installs Python 3.12 and all packages for you — you never create or activate a virtual
environment yourself; just prefix commands with `uv run`.

```bash
uv sync                                     # install everything from uv.lock
cp .env.example .env                        # then set GEMINI_API_KEY
uv run --env-file .env uvicorn app.main:app --reload
```
Open http://localhost:8000 (API docs at `/docs`). The microphone works on `localhost` and HTTPS.

## Everyday commands

| Task | Command |
|------|---------|
| Lint | `uv run ruff check .` |
| Format check | `uv run ruff format --check .` |
| Auto-format (humans only) | `uv run ruff format .` |
| Tests | `uv run pytest -q` |
| Re-seed demo data | `uv run --env-file .env python -m app.seed` |
| Add a package | `uv add package-name` (dev tool: `uv add --dev package-name`) |

## Project layout

```text
voiceops/
├── pyproject.toml / uv.lock    dependencies (uv) + ruff + pytest config
├── Dockerfile                  container image (runs anywhere Docker runs)
├── agent.md                    Hermes agent rules for AI assistants (read this)
├── AGENTS.md, CLAUDE.md        point AI tools to agent.md
├── .claude/settings.json       Claude Code: ask before edits, deny terminal writes
├── .github/                    CI, deploy, CODEOWNERS, PR template
├── docs/                       architecture, implementation, AI Studio and GitHub setup
├── seed_data/                  demo sites/assets + 4 SOP markdown files
├── app/                        FastAPI backend (one job per file)
├── static/                     web voice console + audit view
└── tests/                      policy and API tests (no API key needed)
```
`requirements.txt` from the original plan is replaced by `pyproject.toml` + `uv.lock`.

## Docs
- [Architecture](docs/architecture.md) — components, flow, guardrails
- [Implementation](docs/implementation.md) — schema, SOP rules, tool contracts, API, demo script
- [AI Studio setup](docs/ai-studio-setup.md) — API key, model, limits, running the image
- [GitHub collaboration](docs/github-collaboration.md) — co-worker access with your approval

## CI/CD
- **CI** (`.github/workflows/ci.yml`): every PR and push to `main` runs ruff lint, format check
  and pytest.
- **CD** (`.github/workflows/publish.yml`): after CI passes on `main`, builds the Docker image
  and publishes it to GitHub Container Registry (`ghcr.io`) once you approve the `production`
  environment. No cloud account is needed; the image runs on any Docker host.
