# =============================================================================
# Stage 1: builder — resolve and install dependencies with uv
# =============================================================================
# Using the official uv image with Python 3.12 on Debian Bookworm
FROM ghcr.io/astral-sh/uv:python3.12-bookworm AS builder

WORKDIR /app

# Copy dependency manifests first (layer cache optimization)
COPY pyproject.toml uv.lock* ./

# Install production dependencies only (no dev group)
# --frozen: do not update lockfile
# --no-dev: skip dev dependency group
RUN uv sync --frozen --no-dev

# Copy application source
COPY src/ ./src/

# =============================================================================
# Stage 2: runtime — minimal Python image with the installed virtualenv
# =============================================================================
FROM python:3.12-slim-bookworm AS runtime

# Security: run as non-root user
RUN useradd --create-home --shell /bin/bash appuser

WORKDIR /app

# Copy the virtualenv from builder
COPY --from=builder /app/.venv /app/.venv

# Copy the application source
COPY --from=builder /app/src /app/src

# Copy the Alembic config (lives OUTSIDE src/ at the build-context root).
# Without it `python -m alembic upgrade head` has no script_location / prepend_sys_path
# and the migration Job (B8 Fase D) cannot run. The versions/ + env.py already ship
# under src/. WORKDIR is /app, so alembic.ini resolves at /app/alembic.ini.
COPY alembic.ini ./alembic.ini

# Activate the virtualenv by prepending it to PATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

USER appuser

# =============================================================================
# Default command: API server (uvicorn)
# For the worker, override CMD in docker-compose or K8s PodSpec:
#   CMD ["python", "-m", "arq", "mobeats_kb.infrastructure.workers.worker.WorkerSettings"]
# =============================================================================
EXPOSE 8000

CMD ["uvicorn", "mobeats_kb.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
