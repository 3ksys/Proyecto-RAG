"""Startup health check for the ``mobeats_identity`` connection (design §8 R3).

The second half of R3's promise. ``create_async_engine`` is LAZY — it opens
nothing — so before this check a ``mobeats_identity`` role that was left
``NOLOGIN``, given the wrong password, or never granted its columns passed the
deploy in silence and surfaced on the first real user request as a generic 401,
the same symptom as an invalid token. R3 calls that "la app entera caída con el
mismo síntoma que un token inválido".

These are unit tests: the production ``lifespan`` is never entered by the rest of
the suite (every ``with TestClient(...)`` builds its own ``FastAPI()``), so the
engines and the Arq pool are faked here rather than reached.
"""

from __future__ import annotations

from typing import Any

import pytest


class _FakeConnection:
    def __init__(self, executed: list[str]) -> None:
        self._executed = executed

    async def execute(self, statement: Any, *_a: object, **_kw: object) -> None:
        self._executed.append(str(statement))


class _FakeConnectContext:
    def __init__(self, executed: list[str], failure: BaseException | None) -> None:
        self._executed = executed
        self._failure = failure

    async def __aenter__(self) -> _FakeConnection:
        if self._failure is not None:
            raise self._failure
        return _FakeConnection(self._executed)

    async def __aexit__(self, *_exc: object) -> bool:
        return False


class _FakeEngine:
    """Records whether a connection was opened, and whether dispose() ran."""

    def __init__(self, failure: BaseException | None = None) -> None:
        self.failure = failure
        self.executed: list[str] = []
        self.connect_calls = 0
        self.disposed = False

    def connect(self) -> _FakeConnectContext:
        self.connect_calls += 1
        return _FakeConnectContext(self.executed, self.failure)

    async def dispose(self) -> None:
        self.disposed = True


class _FakeArqPool:
    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


def _cached(value: Any) -> Any:
    """Stand-in for an ``lru_cache``-wrapped factory.

    ``lifespan`` calls ``.cache_clear()`` on these at shutdown, so a bare lambda
    would fail for a reason unrelated to what is under test.
    """

    def _factory() -> Any:
        return value

    _factory.cache_clear = lambda: None  # type: ignore[attr-defined]
    return _factory


@pytest.fixture
def wired_lifespan(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Patch every eager side effect of ``lifespan`` except the identity check."""
    from fastapi import FastAPI

    from mobeats_kb.api import main as main_module
    from mobeats_kb.infrastructure.adapters.queue import arq_adapter

    app_engine = _FakeEngine()
    arq_calls: list[str] = []

    async def _fake_create_arq_pool(redis_url: str) -> _FakeArqPool:
        arq_calls.append(redis_url)
        return _FakeArqPool()

    monkeypatch.setattr(arq_adapter, "create_arq_pool", _fake_create_arq_pool)
    monkeypatch.setattr(main_module, "get_engine", _cached(app_engine))
    monkeypatch.setattr(main_module, "get_sessionmaker", _cached(None))
    monkeypatch.setattr(main_module, "get_identity_sessionmaker", _cached(None))

    def _wire(identity_engine: _FakeEngine) -> tuple[Any, FastAPI, list[str]]:
        monkeypatch.setattr(main_module, "get_identity_engine", _cached(identity_engine))
        return main_module.lifespan, FastAPI(), arq_calls

    return _wire


async def test_lifespan_opens_an_identity_connection_at_startup(wired_lifespan: Any) -> None:
    """A healthy identity role: the check runs, and startup proceeds."""
    identity_engine = _FakeEngine()
    lifespan, app, arq_calls = wired_lifespan(identity_engine)

    async with lifespan(app):
        pass

    assert identity_engine.connect_calls == 1, (
        "lifespan must OPEN an identity connection at startup — create_async_engine is "
        "lazy, so building the engine proves nothing about the role being usable"
    )
    assert identity_engine.executed, "the check must issue a statement, not just connect"
    assert arq_calls, "the healthy path must still create the Arq pool"
    assert identity_engine.disposed, "the identity engine must be disposed at shutdown"


async def test_lifespan_fails_loudly_when_the_identity_connection_is_refused(
    wired_lifespan: Any,
) -> None:
    """A dead identity role MUST abort startup, naming the role and the setting.

    Failing here is the whole point: a rejected deploy is recoverable, a deploy
    that goes green and then 401s every user is not.
    """
    identity_engine = _FakeEngine(failure=OSError("password authentication failed"))
    lifespan, app, _arq_calls = wired_lifespan(identity_engine)

    with pytest.raises(RuntimeError, match="IDENTITY_DATABASE_URL"):
        async with lifespan(app):
            pass


async def test_identity_check_runs_before_the_arq_pool_is_created(wired_lifespan: Any) -> None:
    """Ordering matters: the cheap local check must not queue behind Valkey.

    If the Arq pool were created first, a broken identity role would be reported
    as (or masked by) a Valkey connection problem.
    """
    identity_engine = _FakeEngine(failure=OSError('role "mobeats_identity" cannot log in'))
    lifespan, app, arq_calls = wired_lifespan(identity_engine)

    with pytest.raises(RuntimeError):
        async with lifespan(app):
            pass

    assert arq_calls == [], (
        "the identity health check must run BEFORE create_arq_pool, so a misconfigured "
        "identity role is reported as itself and not behind a Valkey failure"
    )


async def test_identity_failure_message_names_the_role(wired_lifespan: Any) -> None:
    """The message has to be actionable by whoever reads the pod log at 3am."""
    identity_engine = _FakeEngine(failure=OSError("boom"))
    lifespan, app, _arq_calls = wired_lifespan(identity_engine)

    with pytest.raises(RuntimeError, match="mobeats_identity"):
        async with lifespan(app):
            pass


async def test_lifespan_creates_the_in_flight_registry_and_drains_it_at_shutdown(
    wired_lifespan: Any,
) -> None:
    """streaming-e-hilo-de-conversacion D4: the registry belongs to the lifespan.

    Built on a bare ``FastAPI()`` -- the same path as every test above -- so the
    registry cannot come from a module-level assignment on ``api.main.app``. A turn
    spawned while the app is up must still finish when shutdown returns: only the
    drain waits for it.
    """
    import asyncio

    from mobeats_kb.api.in_flight import InFlightTurns

    lifespan, app, _arq_calls = wired_lifespan(_FakeEngine())
    finished: list[str] = []

    async def _turn() -> None:
        await asyncio.sleep(0.05)
        finished.append("t2")

    async with lifespan(app):
        registry = app.state.in_flight_turns
        assert isinstance(registry, InFlightTurns), "startup must install the registry"
        registry.spawn(_turn())
        assert len(registry) == 1

    assert finished == ["t2"], "shutdown must drain the turn in flight, not drop it"
    assert len(registry) == 0


async def test_lifespan_drain_grace_covers_the_configured_turn_ceiling(
    wired_lifespan: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RESILIENCE-002: the drain waits at least a whole turn (ceiling + T2), derived
    from ``turn_max_duration_s`` -- a fixed 25 s would cancel a turn that the
    ceiling still allows to finish."""
    from mobeats_kb.api.in_flight import InFlightTurns
    from mobeats_kb.api.settings import get_settings

    graces: list[float] = []

    async def _record(self: InFlightTurns, grace_s: float) -> None:
        graces.append(grace_s)

    monkeypatch.setattr(InFlightTurns, "drain", _record)
    lifespan, app, _arq_calls = wired_lifespan(_FakeEngine())

    async with lifespan(app):
        pass

    ceiling = get_settings().turn_max_duration_s
    assert len(graces) == 1
    assert graces[0] > ceiling, f"drain grace {graces[0]} s < the turn ceiling {ceiling} s"

    from mobeats_kb.api.in_flight import shutdown_drain_grace_s

    assert graces == [shutdown_drain_grace_s(ceiling)]


def test_in_flight_dependency_fails_loudly_on_an_app_without_the_lifespan() -> None:
    """No silent fallback: a registry nobody drains would lose turns unannounced."""
    from fastapi import FastAPI
    from starlette.requests import Request

    from mobeats_kb.api.dependencies import get_in_flight_turns

    request = Request({"type": "http", "app": FastAPI(), "headers": []})

    with pytest.raises(RuntimeError, match="lifespan"):
        get_in_flight_turns(request)
