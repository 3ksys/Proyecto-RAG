"""Integration-coverage gate — makes a silently-skipped integration suite loud.

WHY THIS EXISTS
---------------
Every fixture under ``tests/integration/**`` wraps ``container.start()`` in a
``try/except`` that calls ``pytest.skip()`` when the Docker daemon is missing.
That is deliberate and useful locally (Docker Desktop on Windows, no Ryuk), but
it has a dangerous consequence in CI: the ``integration`` marker is declared in
``pyproject.toml`` and NEVER deselected, so those modules are collected, skipped
one by one, and ``pytest`` exits 0. The pipeline turns GREEN without having
exercised RLS multi-tenancy, pgvector retrieval, the ARQ queue or the JWT
blacklist. Absence of infrastructure is reported as success.

WHAT IT PROVIDES
----------------
- ``format_skip_summary`` — ALWAYS-ON visibility. Renders a summary line so a
  skipped integration suite is obvious in the job log. Never fails the build.
- ``strict_integration_enabled`` / ``integration_gate_failure`` — OPT-IN hard
  gate. When ``KB_REQUIRE_INTEGRATION`` is truthy, any skipped integration test
  fails the session. A job that is supposed to run the integration suite then
  cannot silently stop running it (e.g. if the Docker service breaks).

The gate defaults to OFF so local runs and the current pipeline keep their
behaviour; enabling the env var is a separate, explicit decision.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

#: Env var that switches the hard gate on. Truthy → skipped integration tests fail.
STRICT_ENV_VAR = "KB_REQUIRE_INTEGRATION"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Cap the node ids listed in the failure message so a fully-skipped suite
#: (~23 modules) does not bury the explanation under hundreds of lines.
_MAX_LISTED = 20

#: Path prefix used as a safety net when a module forgets the marker.
_INTEGRATION_PATH_PREFIX = "tests/integration/"

#: Marker for tests that need a dedicated Postgres CLUSTER (not just a database), so
#: they cannot use an external shared service and must stay on testcontainers.
EXEMPT_MARKER = "requires_docker_cluster"

#: Author-declared skips. `@pytest.mark.skip` / `skipif` are deliberate exclusions
#: visible in the diff and in review; the gate targets ENVIRONMENT-driven skips.
_AUTHOR_SKIP_MARKERS = frozenset({"skip", "skipif"})

#: Everything that excuses a test from the gate.
_EXEMPT_MARKERS = frozenset({EXEMPT_MARKER}) | _AUTHOR_SKIP_MARKERS


def is_gate_exempt(keywords: Iterable[str]) -> bool:
    """Return whether a test is excused from the strict gate.

    Two distinct reasons, both explicit and opt-in:

    - ``requires_docker_cluster`` — roles in Postgres are CLUSTER-wide, so a test
      that pre-creates ``mobeats_app`` before running the migration cannot work
      against a shared CI service where the role already exists. These keep
      spawning their own container.
    - ``skip`` / ``skipif`` — the AUTHOR parked the test on purpose (e.g. an
      upstream library that does not exist yet). No infrastructure can fix that,
      so counting it would make the gate impossible to enable.

    What is NOT exempt, and is exactly what the gate catches: a fixture calling
    ``pytest.skip()`` at runtime because Docker/testcontainers is unreachable.
    """
    return bool(_EXEMPT_MARKERS & set(keywords))


def is_integration_node(node_id: str, keywords: Iterable[str]) -> bool:
    """Return whether a test report belongs to the integration suite.

    Two selectors, deliberately redundant:

    - the ``integration`` marker (authoritative — it is what declares "needs a
      real backend", and it is inherited from module-level ``pytestmark``);
    - the ``tests/integration/`` path prefix, so a module that forgets the
      marker is still gated.

    ``node_id`` always uses forward slashes, including on Windows.
    """
    return "integration" in set(keywords) or node_id.startswith(_INTEGRATION_PATH_PREFIX)


def strict_integration_enabled(env: Mapping[str, str]) -> bool:
    """Return whether the hard gate is enabled in ``env``.

    Absent, empty, or explicitly falsy values keep the gate OFF — the default
    must never change behaviour for someone running the suite locally.
    """
    return env.get(STRICT_ENV_VAR, "").strip().lower() in _TRUTHY


def _unique(node_ids: Iterable[str]) -> list[str]:
    """Dedupe node ids preserving order.

    A single test can be reported skipped more than once (the setup and
    teardown phases each emit a report), so the raw list must not be counted.
    """
    seen: dict[str, None] = {}
    for node_id in node_ids:
        seen.setdefault(node_id, None)
    return list(seen)


def format_skip_summary(skipped: Iterable[str]) -> str | None:
    """Render the always-on warning, or ``None`` when nothing was skipped.

    This NEVER fails the build — it only guarantees the condition is visible.
    """
    unique = _unique(skipped)
    if not unique:
        return None
    # ASCII only: this string is written to the terminal, and a Windows cp1252
    # console mangles non-ASCII punctuation (an em-dash renders as a replacement char).
    return (
        f"{len(unique)} integration test(s) were SKIPPED - Docker/testcontainers "
        f"unavailable. The suite reported success WITHOUT exercising them. "
        f"Set {STRICT_ENV_VAR}=1 to make this a failure."
    )


def integration_gate_failure(*, strict: bool, skipped: Iterable[str]) -> str | None:
    """Return the failure message when the gate must fail, else ``None``.

    Args:
        strict: result of :func:`strict_integration_enabled`.
        skipped: node ids of integration tests reported as skipped.
    """
    if not strict:
        return None
    unique = _unique(skipped)
    if not unique:
        return None

    listed = "\n".join(f"  - {node_id}" for node_id in unique[:_MAX_LISTED])
    hidden = len(unique) - _MAX_LISTED
    overflow = f"\n  ... and {hidden} more" if hidden > 0 else ""

    return (
        f"{len(unique)} integration test(s) did not run while {STRICT_ENV_VAR} "
        f"is enabled:\n"
        f"{listed}{overflow}\n"
        f"The integration suite needs a reachable Docker daemon (testcontainers). "
        f"Provision it for this job, or unset {STRICT_ENV_VAR} to accept "
        f"skipping integration coverage."
    )
