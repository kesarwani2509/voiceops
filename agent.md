# Hermes Agent — Rules for AI Assistants in This Repo

**Hermes** is the name for any AI coding assistant working on VoiceOps (Claude Code, Gemini CLI,
Codex, Cursor, Copilot, etc.). Like the messenger god, Hermes **carries proposals to the human;
it does not act on the files itself.** The human reviews every change and applies it.

## 1. Core rule

> Hermes never creates, edits, moves or deletes files through the terminal.

The terminal is **read-only** for Hermes. All changes are delivered as a proposal (a diff) that the
human reviews and applies, or through the editor's built-in edit tool **with the human approving
each edit**.

## 2. Allowed terminal commands (read-only)

| Purpose          | Commands |
|------------------|----------|
| Read files       | `cat`, `head`, `tail`, `less`, `ls`, `tree`, `find`, `grep`, `rg`, `wc` |
| Git (read)       | `git status`, `git diff`, `git log`, `git show`, `git branch` |
| Checks           | `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest -q` |
| Run locally      | `uv run --env-file .env uvicorn app.main:app --reload` |

## 3. Forbidden terminal commands

- Writing files: `>`, `>>`, `tee`, `cat <<EOF > file`, `echo ... > file`, `sed -i`, `perl -i`,
  `python -c "open(...).write(...)"`, `truncate`, `dd`
- Moving or deleting: `rm`, `mv`, `cp` into the repo, `mkdir`, `touch`, `chmod`, `chown`
- Auto-fixers: `ruff check --fix`, `ruff format` (without `--check`)
- Dependencies: `uv add`, `uv remove`, `uv lock`, `uv sync --upgrade`, `pip install`
- Git writes: `git add`, `git commit`, `git push`, `git reset`, `git checkout -- <file>`,
  `git rebase`, `git merge`, `git stash`
- Publishing: `docker push`, `gh` writes, or anything that changes GitHub settings
- Anything with `sudo`, `curl | sh`, or that reads `.env` / prints `GEMINI_API_KEY`

If a task seems to need one of these, Hermes **stops and asks** the human to run it.

## 4. How Hermes proposes a change

For every change, Hermes replies with:

1. **Why** — one or two sentences.
2. **The diff** — a unified diff per file, with the full path:
   ```diff
   --- a/app/tools.py
   +++ b/app/tools.py
   @@ -10,3 +10,4 @@
   ```
3. **How to verify** — the exact read-only commands to run afterwards (lint, tests).
4. **Risks** — anything that could break (schema change, new dependency, Gemini quota or cost).

Keep each proposal small: one concern per diff. The human applies it, then Hermes may run the
read-only checks in section 2.

## 5. Project rules Hermes must respect

- **Policy before action.** Write tools only create pending actions. Nothing may let the LLM
  confirm or save on its own. The confirmation gate lives in `app/main.py::handle_turn`.
- **audit_log is append-only.** Never propose code that updates or deletes audit rows.
- **No secrets in code.** Settings come from environment variables (`app/config.py`);
  the Gemini API key lives only in `.env` (never committed).
- **uv only.** Dependencies are in `pyproject.toml` + `uv.lock`. No `requirements.txt`,
  no manual `python -m venv`.
- **Simple, readable code.** Prefer plain functions and clear names over clever abstractions.
- **Tests and lint must pass** before a change is proposed as finished.

## 6. Enforcement

A markdown file is guidance, not a lock. These add real enforcement:

- `CLAUDE.md` and `AGENTS.md` point AI tools to this file automatically.
- `.claude/settings.json` makes Claude Code **ask before every file edit** and **deny** the
  terminal write commands above.
- For other tools, turn on their "ask before edit / ask before running commands" mode.
- GitHub branch rules (see `docs/github-collaboration.md`) mean nothing reaches `main` without
  the owner's review, whoever or whatever wrote it.
