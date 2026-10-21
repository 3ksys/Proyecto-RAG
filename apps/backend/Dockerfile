# syntax=docker/dockerfile:1
# =============================================================================
# Stage 1: builder — resolve and install dependencies with uv
# =============================================================================
# Using the official uv image with Python 3.12 on Debian Bookworm
FROM ghcr.io/astral-sh/uv:python3.12-bookworm AS builder

WORKDIR /app

# sources-debt-paydown C2 (design.md D9, ADR-025): bake the BGE-m3 tokenizer
# into the image at BUILD TIME instead of letting the worker fetch it from the
# HuggingFace Hub at startup. Pinned by a 40-char immutable revision hash (a
# future upstream commit cannot change what this URL resolves to) AND verified
# by --checksum (proves the bytes that actually arrive). This layer is placed
# BEFORE the dependency-manifest COPY so it caches independently of
# pyproject.toml/uv.lock churn. tokenizer.json is pure JSON — architecture-
# neutral — so this single ~16.3 MiB layer serves both amd64 and arm64 builds
# without multiplying per-arch, unlike a compiled artifact.
#
# Fallback if the BuildKit frontend lacks `--checksum` support (requires
# Dockerfile syntax >= 1.6 / buildx >= 0.11 — the `# syntax=` line above pins
# a compatible frontend explicitly):
#   RUN curl -fsSL -o /opt/tokenizers/bge-m3/tokenizer.json \
#         https://huggingface.co/BAAI/bge-m3/resolve/5617a9f61b028005a4858fdac845db406aefb181/tokenizer.json \
#     && echo "21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08  /opt/tokenizers/bge-m3/tokenizer.json" \
#         | sha256sum -c -
ADD --checksum=sha256:21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08 \
    https://huggingface.co/BAAI/bge-m3/resolve/5617a9f61b028005a4858fdac845db406aefb181/tokenizer.json \
    /opt/tokenizers/bge-m3/tokenizer.json
# ADD <url> lands the file root-owned with mode 0600; appuser (runtime stage)
# must be able to read it.
RUN chmod -R a+rX /opt/tokenizers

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

# sources-debt-paydown C2 (design.md D9): the tokenizer baked into the builder
# stage above, in a single COPY (one layer, arch-neutral — see the builder-stage
# comment for the full rationale).
COPY --from=builder /opt/tokenizers /opt/tokenizers

# Copy the Alembic config (lives OUTSIDE src/ at the build-context root).
# Without it `python -m alembic upgrade head` has no script_location / prepend_sys_path
# and the migration Job (B8 Fase D) cannot run. The versions/ + env.py already ship
# under src/. WORKDIR is /app, so alembic.ini resolves at /app/alembic.ini.
COPY alembic.ini ./alembic.ini

# `bootstrap_admin.py`, for the SAME reason alembic.ini is here: a Job in the VPC
# runs it against RDS, and the image is the only way code gets in there.
#
# WHY IT HAS TO SHIP: identity-authz-and-areas moved authorization into the
# database, so after its migration `users` is EMPTY and NOBODY can log in until the
# first org_admin row exists — `GET /me` answers 401 "no user for this email" to
# everyone. This script is the one thing standing between a successful deploy and a
# locked-out environment (`infra/secrets/60-bootstrap-admin.yaml` runs it).
#
# WHY THE SCRIPT AND NOT SQL INLINED IN THE JOB: the sibling seed Job
# (`infra/secrets/50-seed-org-project.yaml`) inlines its Python in a heredoc. That
# works, but it means what runs in AWS is a COPY of logic that has a test
# (`tests/integration/test_bootstrap_admin_cli.py` pins the idempotency and the
# ON CONFLICT behaviour) rather than the tested artifact. For an insert that creates
# the first administrator, the artifact under test is the one that should run.
#
# ONE FILE, NOT `scripts/`: the rest of that directory is developer-machine tooling
# (`kubectl-dev.sh`, `scale-worker.sh`, the seed scripts) with no business in a
# runtime image, and there is no `.dockerignore` here — a directory COPY would drag
# `__pycache__` in too.
COPY scripts/bootstrap_admin.py ./scripts/bootstrap_admin.py

# Activate the virtualenv by prepending it to PATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
# sources-debt-paydown C2 (design.md D9): BgeTokenCounter (resolved in
# worker_settings.py's composition root) loads this file via Tokenizer.from_file —
# zero outbound network at worker startup or ingestion time.
ENV KB_BGE_TOKENIZER_PATH="/opt/tokenizers/bge-m3/tokenizer.json"

USER appuser

# =============================================================================
# Default command: API server (uvicorn)
# For the worker, override CMD in docker-compose or K8s PodSpec:
#   CMD ["python", "-m", "arq", "mobeats_kb.infrastructure.workers.worker.WorkerSettings"]
# =============================================================================
EXPOSE 8000

# --timeout-graceful-shutdown (RESILIENCE-002): without it uvicorn waits for open
# connections with NO limit before the lifespan shutdown, so the drain of turns in
# flight never ran before Kubernetes' SIGKILL. 135 s = the longest turn the settings
# accept (TURN_MAX_DURATION_S <= 120) + its T2 margin (10) + 5 s to send the
# terminal: an open stream ends by then. The chart's terminationGracePeriodSeconds is sized above this PLUS the
# drain; tests/unit/test_shutdown_budget.py pins the relation.
CMD ["uvicorn", "mobeats_kb.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "135"]

# The commit this image was built from (git-sha-en-la-imagen). evaluate_answers writes it
# as `git_sha` in its report (report.py, git_sha_from_env), so two runs can be tied to a
# commit. CI passes it (.gitlab/ci/build.yml, .buildkit_ecr: build-arg:GIT_SHA=$CI_COMMIT_SHA);
# a local build without --build-arg leaves it empty and the report writes null.
# LAST on purpose: the SHA changes on every commit, and here it only touches metadata, so
# the heavy RUN/COPY layers above keep their cache. tests/unit/test_image_git_sha.py pins it.
ARG GIT_SHA=""
ENV GIT_SHA=${GIT_SHA}
LABEL org.opencontainers.image.revision=${GIT_SHA}
