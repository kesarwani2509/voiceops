# VoiceOps — Bilingual Voice-to-Action Field & Compliance Agent

A technician speaks a field update in Hindi, English or Hinglish. VoiceOps (Gemini on Vertex AI)
extracts the details, checks SOP / warranty / SLA rules, reads back the action, and saves the
visit log or ticket **only after the technician confirms**. Every step goes to an append-only
audit log.

> Team VoiceOps · PS 02 — Voice-Driven Agentic Workflow Automation

## Quick start (local)

You need [uv](https://docs.astral.sh/uv/) and the [gcloud CLI](https://cloud.google.com/sdk).
uv installs Python 3.12 and all packages for you — you never create or activate a virtual
environment yourself; just prefix commands with `uv run`.

```bash
uv sync                                     # install everything from uv.lock
cp .env.example .env                        # then set GOOGLE_CLOUD_PROJECT
gcloud auth application-default login       # lets the app use Gemini with your GCP credits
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
├── Dockerfile                  Cloud Run image
├── agent.md                    Hermes agent rules for AI assistants (read this)
├── AGENTS.md, CLAUDE.md        point AI tools to agent.md
├── .claude/settings.json       Claude Code: ask before edits, deny terminal writes
├── .github/                    CI, deploy, CODEOWNERS, PR template
├── docs/                       architecture, implementation, GCP and GitHub setup
├── seed_data/                  demo sites/assets + 4 SOP markdown files
├── app/                        FastAPI backend (one job per file)
├── static/                     web voice console + audit view
└── tests/                      policy and API tests (no GCP needed)
```
`requirements.txt` from the original plan is replaced by `pyproject.toml` + `uv.lock`.

## Docs
- [Architecture](docs/architecture.md) — components, flow, guardrails
- [Implementation](docs/implementation.md) — schema, SOP rules, tool contracts, API, demo script
- [GCP setup](docs/gcp-setup.md) — Cloud Run, Vertex AI, keyless GitHub deploys
- [GitHub collaboration](docs/github-collaboration.md) — co-worker access with your approval

## CI/CD
- **CI** (`.github/workflows/ci.yml`): every PR and push to `main` runs ruff lint, format check
  and pytest.
- **CD** (`.github/workflows/deploy.yml`): after CI passes on `main`, deploys to Cloud Run
  once you approve the `production` environment.
