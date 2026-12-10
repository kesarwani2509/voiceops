FROM python:3.12-slim

# uv binary (pinned version, copied from the official image)
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    DB_PATH=/tmp/voiceops.db

# Install dependencies first (cached layer), then copy the code.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY seed_data ./seed_data
COPY static ./static

# Download the ChromaDB embedding model at build time so cold starts are fast.
RUN python -c "from app.sop_store import warm_up; warm_up()"

# Cloud Run sends traffic to $PORT (default 8080).
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
