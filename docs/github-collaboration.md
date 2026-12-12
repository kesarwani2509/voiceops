# GitHub Setup: Collaborate Without Losing Control

Goal: your co-worker can read the code, work on branches and open pull requests, but **nothing
reaches `main` or gets deployed without your explicit approval.**

## Important: which plan you are on matters

| Situation | Branch protection on a **private** repo? | Use |
|-----------|-----------------------------------------|-----|
| GitHub Free, personal account | ❌ Not available | **Option B** |
| GitHub Pro (free for students via the GitHub Student Developer Pack), or a Team org | ✅ | **Option A** (best) |
| Public repo (any plan) | ✅ | **Option A** |

Also note: on a **personal** repo, every collaborator gets *Write* access — there is no
"read-only" choice. That is why Option A relies on rules, and Option B uses a free organization.

---

## Step 1 — Create the repo and push the code

```bash
cd voiceops
git init -b main
git add .
git commit -m "Initial VoiceOps prototype"
# Create an EMPTY private repo named voiceops on github.com first, then:
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/voiceops.git
git push -u origin main
```
Edit `.github/CODEOWNERS` and replace `YOUR_GITHUB_USERNAME` before pushing.

---

## Option A — Write access + rules (needs Pro/Team, or a public repo)

1. **Add the co-worker**: Settings → Collaborators → *Add people* → their username.
2. **Create a ruleset**: Settings → Rules → Rulesets → *New branch ruleset*.
   - Name: `protect-main`, Enforcement: **Active**
   - Target branches: *Include default branch*
   - Bypass list: **leave empty** (even you go through PRs — safest), or add only yourself
   - Turn on:
     - ✅ Restrict deletions
     - ✅ Block force pushes
     - ✅ Require a pull request before merging
       - Required approvals: **1**
       - ✅ Dismiss stale pull request approvals when new commits are pushed
       - ✅ Require review from Code Owners
       - ✅ Require approval of the most recent reviewable push
     - ✅ Require status checks to pass → add **`lint-and-test`** (appears after CI runs once)
3. Because `CODEOWNERS` lists only you, **only your approval can unlock a merge**.
4. **Protect deployments**: Settings → Environments → *New environment* `production`
   - ✅ Required reviewers → add yourself
   - ✅ Prevent self-review: leave **off** (so you can approve your own deploys)
   - Deployment branches: *Selected branches* → `main`
5. **Actions settings**: Settings → Actions → General
   - Workflow permissions: **Read repository contents**
   - ❌ Allow GitHub Actions to create and approve pull requests

What the co-worker can do: push to their own branches, open PRs, comment.
What they cannot do: push to `main`, merge, force-push, delete `main`, or deploy.

---

## Option B — Free plan: read-only + fork workflow

1. Create a free **organization** (github.com → + → New organization → Free).
2. Transfer the repo to it: repo Settings → General → *Transfer ownership*. You remain Owner.
3. Org Settings → Member privileges:
   - Base permissions: **No permission**
   - ✅ Allow forking of private repositories
4. Invite the co-worker to the org, then repo Settings → Collaborators and teams →
   add them with role **Read**.
5. They **fork** the repo, work in their fork, and open a pull request to yours.
   With Read access they physically cannot push to your repo — you merge only what you approve.
6. Settings → Actions → General → *Fork pull request workflows in private repositories*:
   ✅ Run workflows from fork pull requests, ✅ Require approval for fork PR workflows,
   ❌ Send secrets/variables to workflows from fork pull requests.
7. Create the `production` environment with yourself as required reviewer (as in Option A, step 4).

---

## Why your API key stays safe either way
- The Gemini API key is **never stored in GitHub** — not in code and not in Actions secrets.
  CI tests use a fake agent, so they need no key.
- Your co-worker uses **their own** AI Studio key in their own `.env`; do not share yours.
- The image-publish job only runs from `main` in the `production` environment, which waits
  for you.
- `.env` is in `.gitignore`. Never commit it.

## Daily workflow for the co-worker
```bash
git checkout -b feature/short-name
# make changes
uv run ruff check . && uv run ruff format --check . && uv run pytest -q
git push -u origin feature/short-name     # or to their fork in Option B
# open a Pull Request on GitHub → wait for CI ✅ and your review
```
