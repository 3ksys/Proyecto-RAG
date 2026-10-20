"""The api pod's shutdown budget: ONE relation across Dockerfile, chart and settings.

RESILIENCE-002 (review of streaming-e-hilo-de-conversacion). On SIGTERM:

1. uvicorn stops accepting and waits for the open connections -- a stream stays
   open until its turn's terminal is sent -- for at most
   ``--timeout-graceful-shutdown`` (G), then cancels them;
2. only THEN does the lifespan shutdown run, draining the detached producers
   (``InFlightTurns.drain``) for at most D = turn ceiling + T2 margin;
3. Kubernetes SIGKILLs the pod at ``terminationGracePeriodSeconds`` (K).

Without G, uvicorn waits with NO limit, the drain never starts before the
default 30 s SIGKILL, and a long turn is lost with no log and no span. The three
numbers live in three files and drift independently, so this test pins their
relation against the LONGEST turn the settings accept (the top of
``turn_max_duration_s``'s range), not only today's default: an operator who raises
the ceiling within its validated range MUST NOT break the budget.

Read as text/YAML, like ``test_values_dev_observability.py``: the backend suite
does not depend on the helm binary.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
_DOCKERFILE = _REPO_ROOT / "apps" / "backend" / "Dockerfile"
_API_DEPLOYMENT = _REPO_ROOT / "charts" / "mobeats-kb" / "templates" / "api-deployment.yaml"
_FLAG = "--timeout-graceful-shutdown"


def _api_command() -> list[str]:
    lines = [
        line
        for line in _DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if line.startswith("CMD ")
    ]
    assert len(lines) == 1, f"exactly one CMD in the api Dockerfile; got {lines}"
    command = json.loads(lines[0].removeprefix("CMD "))
    assert isinstance(command, list)
    return [str(part) for part in command]


def test_the_api_shutdown_budget_is_ordered_and_covers_the_longest_turn() -> None:
    """K > G + D and G > D >= ceiling + T2 margin, for the longest accepted ceiling."""
    command = _api_command()
    assert command[0] == "uvicorn"
    assert _FLAG in command, (
        "uvicorn without --timeout-graceful-shutdown waits for open streams with no "
        "limit, so the lifespan drain may never run before Kubernetes' SIGKILL"
    )
    graceful = float(command[command.index(_FLAG) + 1])

    deployment = _API_DEPLOYMENT.read_text(encoding="utf-8")
    match = re.search(r"^\s*terminationGracePeriodSeconds:\s*(\d+)\s*$", deployment, re.M)
    assert match, "the api deployment MUST size terminationGracePeriodSeconds itself"
    grace = int(match.group(1))

    from mobeats_kb.api.in_flight import TURN_T2_MARGIN_S, shutdown_drain_grace_s
    from mobeats_kb.ports.query_tuning_port import TURN_MAX_DURATION_RANGE_S

    longest_turn = TURN_MAX_DURATION_RANGE_S[1]
    drain = shutdown_drain_grace_s(longest_turn)

    assert TURN_T2_MARGIN_S > 0
    assert drain >= longest_turn + TURN_T2_MARGIN_S, "the drain covers a whole turn and its T2"
    assert graceful > drain, (
        "a stream's connection closes only after its turn's terminal: uvicorn MUST "
        "wait at least a whole turn and its T2 before cancelling it"
    )
    assert grace > graceful + drain, (
        f"terminationGracePeriodSeconds={grace} MUST exceed uvicorn's wait ({graceful}) "
        f"plus the lifespan drain ({drain}), or the SIGKILL lands mid-drain"
    )
    # Sized, not padded: G is the drain plus a 5 s send margin, K is G + D plus a 15 s
    # exit margin, and the worst-case wait of a pod stays under 300 s (user decision:
    # the ceiling's maximum is 120 s, so the budget is ~280 s, not ~640 s).
    assert graceful - drain <= 5, f"uvicorn waits {graceful - drain} s more than the drain"
    assert grace - (graceful + drain) <= 15, f"{grace} s grace is padded past G + D"
    assert grace <= 300, f"worst-case pod termination wait {grace} s"
