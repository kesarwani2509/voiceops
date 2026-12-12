# Google AI Studio Setup

VoiceOps uses **Gemini through Google AI Studio** with a single API key.
No Google Cloud project, billing setup or `gcloud` CLI is needed.

## 1. Get an API key
1. Open https://aistudio.google.com/apikey and sign in with your Google account.
2. Click **Create API key** and copy it.

## 2. Use it locally
```bash
cp .env.example .env
# edit .env:  GEMINI_API_KEY=your-key
uv run --env-file .env uvicorn app.main:app --reload
```
Open http://localhost:8000.

## 3. Pick a model
`GEMINI_MODEL` defaults to **`gemini-3.5-flash`** (GA, handles audio input and tool calling).

The app only accepts **Gemini 3.5 or newer**. `app/config.py` checks the name at startup and
stops with a clear error for older models (for example `gemini-2.5-flash` or
`gemini-3.1-flash-lite`) and for aliases like `gemini-flash-latest`.

| Want | Set `GEMINI_MODEL` to |
|------|-----------------------|
| Default, best balance | `gemini-3.5-flash` |
| Cheaper / faster "Lite" | a 3.5+ Flash-Lite model once AI Studio lists one, e.g. `gemini-3.5-flash-lite` |
| A newer release | its exact name from AI Studio, e.g. `gemini-4.0-flash` |

Always copy the exact model name from AI Studio. To change the minimum version, edit
`MIN_GEMINI_VERSION` in `app/config.py`.

Gemini 3.x notes already applied in the code: the agent keeps the default temperature
(Google advises against lowering it), and transcription uses `thinking_level=LOW` for speed.

### If you hit `429 RESOURCE_EXHAUSTED`
Free-tier quota is counted **per project and per model** (for example 20 requests per day).
One voice turn can use about 4 requests (transcription, tool calls, final reply), so a
free model runs out after a handful of turns. What to do:
1. **Fallback models (built in):** `GEMINI_FALLBACK_MODELS` lists backups. When the main
   model returns 429, the app switches to the next one automatically, keeping the chat history.
2. **Change `GEMINI_MODEL`** to another 3.5+ model: each model has its own daily allowance.
3. **New API key in a new project:** in AI Studio create a project, then a key for it. Quota is per project.
4. **Enable billing** on the AI Studio project for much higher limits (small usage costs very little).
5. **Wait:** the daily limit resets; the error message says how long.
Before recording a demo, test with 2–3 turns only, so you keep enough requests for the real take.

## 4. Keep the key safe
- `.env` is in `.gitignore` — never commit it, never paste the key into code, issues or chat.
- Each developer (including your co-worker) should use **their own** key in their own `.env`.
- If a key leaks, delete it in AI Studio and create a new one.
- When you host the app, set `GEMINI_API_KEY` as a secret environment variable in the
  hosting platform's settings, never in the image or repository.

## 5. Free tier: know the limits
- The free tier has per-minute and per-day request limits. If you see `429 RESOURCE_EXHAUSTED`,
  wait a minute or switch to a lighter model.
- On the free tier, Google may use prompts and responses to improve its products. Use only
  **demo data** (like `seed_data/`) — no real customer or personal data — unless you enable
  billing on the key, which switches to paid-tier data terms.

## 6. Running the Docker image
CI publishes the image to GitHub Container Registry after you approve the `production`
environment. Run it anywhere Docker runs:
```bash
docker run -p 8080:8080 -e GEMINI_API_KEY=your-key ghcr.io/YOUR_GITHUB_USERNAME/voiceops:latest
```
Or build locally: `docker build -t voiceops . && docker run -p 8080:8080 --env-file .env voiceops`.

Note: the microphone only works on `localhost` or over HTTPS, so a hosted demo needs an HTTPS URL
(most hosting platforms provide one automatically).

## Troubleshooting
| Symptom | Fix |
|---------|-----|
| "Gemini is not configured" | `GEMINI_API_KEY` missing — check `.env` and that you used `--env-file .env` |
| `400 API key not valid` | Copy the key again from AI Studio; no quotes or spaces in `.env` |
| `429 RESOURCE_EXHAUSTED` | Free-tier limit reached; wait, or use another model |
| Model not found | Use a model name exactly as shown in AI Studio |
| "GEMINI_MODEL=... is not allowed" | The model is older than 3.5; use `gemini-3.5-flash` or newer |
