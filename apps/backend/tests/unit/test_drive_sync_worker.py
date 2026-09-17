"""Unit: the Drive sync CRON and the composition root that makes the engine run.

Cluster F (tasks 2.40 / 2.41). The engine itself is covered by
``test_sync_drive_corpus.py`` and ``test_drive_file_state_machine.py``; what is
pinned HERE is the wiring, which is the part no engine test can see:

* the cron is registered in ``WorkerSettings`` — an unregistered cron is a
  worker that simply never syncs, with every engine test green;
* the arq function the API enqueues (``initial_sync``) is registered under
  EXACTLY that name. arq never warns about a job enqueued to an unknown
  function: it is accepted, stored, and never run. The producer
  (``areas._INITIAL_SYNC_TASK``) and the consumer are asserted against each
  other rather than against a literal, so a rename on either side fails here;
* the policy flag really gates the cron, and neither a held lock nor an
  unexpected exception takes the worker down with it.

The clause "AND el cursor del corpus no avanzó" of the exception scenario is
verified where the cursor lives, at the engine level, by
``test_drive_sync_failed_run_does_not_advance_the_cursor``. At this layer the
engine is a double, so asserting it here would assert the double.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from mobeats_kb.application.use_cases.sync_drive_corpus import (
    InitialSyncResult,
    SyncRunResult,
)
from mobeats_kb.ports.drive_sync_repository_port import CorpusLockUnavailable

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

_ORG_A = "11111111-1111-1111-1111-111111111111"
_ORG_B = "22222222-2222-2222-2222-222222222222"
_DRIVE_A = "0AAcorpusA"
_DRIVE_B = "0AAcorpusB"
_SYNC_DSN = "postgresql+asyncpg://mobeats_drive_sync:pw@db:5432/mobeats_kb"


@pytest.fixture(autouse=True)
def _clear_settings_cache() -> Iterator[None]:
    """``get_settings`` is ``lru_cache``d, so a patched env must be forgotten.

    Without the teardown half, the LAST test to set an env var here would leak
    its Settings into every later test in the session — including ones that
    never mention Drive.
    """
    from mobeats_kb.api import settings as settings_mod

    settings_mod.get_settings.cache_clear()
    yield
    settings_mod.get_settings.cache_clear()


def _configure(
    monkeypatch: pytest.MonkeyPatch,
    *,
    enabled: bool = True,
    dsn: str = _SYNC_DSN,
) -> None:
    from mobeats_kb.api import settings as settings_mod

    monkeypatch.setenv("DRIVE_SYNC_ENABLED", "true" if enabled else "false")
    monkeypatch.setenv("DRIVE_SYNC_DATABASE_URL", dsn)
    settings_mod.get_settings.cache_clear()


class _FakeRuntime:
    """Stands in for every adapter the cron would otherwise build.

    It records what it was ASKED to do, which is the only observable the wiring
    has: whether a corpus was visited, whether the sweep carried on after one of
    them refused, and whether the outward-facing resources were released.
    """

    def __init__(
        self,
        corpora: Sequence[tuple[str, str]] = (),
        *,
        raises: dict[str, Exception] | None = None,
    ) -> None:
        self._corpora = list(corpora)
        self._raises = raises or {}
        self.ran: list[tuple[str, str]] = []
        #: El reparto que el barrido le comunico a cada corpus (C-8). Sin este
        #: registro, "el techo global se divide" no seria observable en esta capa.
        self.shares: list[int] = []
        self.initial: list[tuple[str, str]] = []
        self.closed = False

    async def list_corpora(self) -> list[tuple[str, str]]:
        return list(self._corpora)

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1
    ) -> SyncRunResult:
        self.ran.append((org_id, drive_id))
        self.shares.append(corpora_in_tick)
        error = self._raises.get(drive_id)
        if error is not None:
            raise error
        return SyncRunResult(drained=2, dispatched=1)

    async def run_initial(self, org_id: str, collection_id: str) -> InitialSyncResult:
        self.initial.append((org_id, collection_id))
        return InitialSyncResult(listed=3)

    async def aclose(self) -> None:
        self.closed = True


def _refuse_to_build(_ctx: dict[str, Any]) -> Any:
    """A runtime factory that is a failure the moment it is CALLED.

    "No Drive call and no enqueued job" is asserted as "nothing was even built":
    a factory that never runs cannot open an httpx client, mint a WIF token or
    reach Redis, so the absence is structural instead of a count of zero.
    """
    raise AssertionError("the disabled cron MUST NOT build any adapter")


# --------------------------------------------------------------------------- #
# 2.40 — registration
# --------------------------------------------------------------------------- #


def test_worker_settings_registers_the_drive_sync_cron() -> None:
    """spec `queue-arq` §cron-de-sync-de-drive-apagado-por-defecto-y-sin-solapamiento."""
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    registered = [job for job in WorkerSettings.cron_jobs if job.coroutine is run_drive_sync]

    assert len(registered) == 1, (
        "el cron de sync de Drive MUST estar registrado, exactamente una vez"
    )
    job = registered[0]
    # `unique` is what keeps two replicas from draining the same corpus at the
    # same minute. The row lock would still refuse the second one, but paying a
    # whole tick to learn that is a worse default.
    assert job.unique is True
    # A janitor that retries is a janitor that doubles down while the system is
    # already having a bad time; the next tick is the retry.
    assert job.max_tries == 1
    assert job.run_at_startup is False
    assert job.timeout_s is not None, "una corrida sin techo puede retener el lock del corpus"


def test_worker_settings_registers_the_initial_sync_under_the_name_the_api_enqueues() -> None:
    """The producer and the consumer are asserted against EACH OTHER.

    `areas.py` is the only producer of this job and it enqueues by string. arq
    accepts a job for a function it does not know and never runs it — no
    warning, no error, every test green. Comparing both sides to the same symbol
    is what makes a rename on either side fail here instead of in production.
    """
    from arq.worker import func as arq_func

    from mobeats_kb.api.routers.areas import _INITIAL_SYNC_TASK
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings

    registered = {arq_func(fn).name for fn in WorkerSettings.functions}

    assert _INITIAL_SYNC_TASK in registered, (
        f"el worker MUST registrar {_INITIAL_SYNC_TASK!r}; registra {sorted(registered)}"
    )


# --------------------------------------------------------------------------- #
# 2.40 — the cron's behaviour
# --------------------------------------------------------------------------- #


async def test_drive_sync_cron_is_a_noop_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """``GIVEN el sync deshabilitado ... THEN no llama a Drive ni encola nada.``

    The flag is POLICY and gates both triggers (D25). Here it gates the cron;
    `test_disabled_sync_flag_also_disables_the_enqueue_on_link` gates the other.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch, enabled=False)

    result = await run_drive_sync({}, runtime_factory=_refuse_to_build)

    assert result["status"] == "disabled"
    assert result["drained"] == 0
    assert result["dispatched"] == 0


async def test_drive_sync_cron_is_a_noop_without_the_sweep_dsn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CAPACITY, not policy (D25): no cross-tenant DSN, no cursor sweep.

    Same precedent as `reconciler_database_url`: the role ships NOLOGIN, so an
    unwired environment is the expected state and NOT a cron that fails every
    fifteen minutes. The distinction from the flag above is the whole point of
    having two settings — conflating them is what produced the half-lever.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch, enabled=True, dsn="")

    result = await run_drive_sync({}, runtime_factory=_refuse_to_build)

    assert result["status"] == "unconfigured"


async def test_drive_sync_cron_skips_when_another_run_holds_the_corpus_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``THEN la segunda termina sin procesar ítems y sin error.``

    The second corpus in the list is what makes this test worth writing: a held
    lock must skip ONE corpus, not abort the sweep. Treating it as fatal would
    let a single busy corpus starve every other tenant on the same tick.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)],
        raises={_DRIVE_A: CorpusLockUnavailable("another run is draining")},
    )

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert result["status"] == "ok", "un lock tomado NO es un error de la corrida"
    assert result["skipped"] == 1
    assert runtime.ran == [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)]
    assert result["dispatched"] == 1, "el corpus libre SÍ se procesó"


async def test_drive_sync_cron_exception_does_not_crash_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``THEN el worker sigue vivo y procesando otros jobs.``

    An exception that escaped would be counted by arq as a failed cron and —
    worse — would take every corpus after the failing one with it.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)],
        raises={_DRIVE_A: RuntimeError("Drive answered something nobody expected")},
    )

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert result["status"] == "failed", "la corrida MUST terminar marcada como fallida"
    assert result["failed"] == 1
    assert runtime.ran == [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)]
    assert runtime.closed is True, "los recursos se sueltan incluso cuando una corrida falla"


def test_the_corpus_lock_cannot_outlive_the_cron_that_holds_it() -> None:
    """2.42: the DB ceiling must never reap a run arq would still let finish.

    The lock transaction sits idle for the whole drain, so
    ``idle_in_transaction_session_timeout`` is the one GUC that bounds how long a
    zombie holder keeps the cursor row. It is only a safety net if it fires
    AFTER arq's own timeout: set below it, the ceiling would kill healthy runs
    mid-drain and the failure would look like a database problem.

    This pins the RELATIONSHIP, not either number — raising the cron's timeout
    past the ceiling is precisely the edit this test exists to stop.
    """
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings
    from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
        _LOCK_HOLD_TIMEOUT_MS,
    )
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    cron_job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is run_drive_sync)
    assert cron_job.timeout_s is not None

    assert _LOCK_HOLD_TIMEOUT_MS / 1000 > cron_job.timeout_s, (
        "el techo de la base MUST quedar POR ENCIMA del timeout del cron: por debajo "
        "cosecha corridas sanas en pleno drenado"
    )


# --------------------------------------------------------------------------- #
# 2.41 — the job the API enqueues
# --------------------------------------------------------------------------- #


async def test_initial_sync_job_runs_the_existing_engine_for_the_collection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The job is an ENTRY POINT, not a second engine.

    `SyncDriveCorpusUseCase.run_initial_sync` already implements D23/D24 and its
    payload matches what `areas.py` enqueues. Anything here that re-listed a
    folder by itself would be a second implementation of the initial sync, free
    to drift from the one the tests cover.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import initial_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime()

    result = await initial_sync(
        {},
        org_id=_ORG_A,
        project_ids=["33333333-3333-3333-3333-333333333333"],
        collection_id="33333333-3333-3333-3333-333333333333",
        runtime_factory=lambda _ctx: runtime,
    )

    assert runtime.initial == [(_ORG_A, "33333333-3333-3333-3333-333333333333")]
    assert result["listed"] == 3
    assert runtime.closed is True


async def test_initial_sync_job_does_not_need_the_cross_tenant_dsn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The DSN is the CRON's capability, and only the cron's (D25).

    The initial sync is told its org in the payload, so it never reads cursors
    across tenants and has nothing to ask `mobeats_drive_sync` for. Gating it on
    that DSN would silently disable the low-latency trigger in every environment
    where only the API half is wired, and the folder would sit `pendiente` until
    a cron that is also disabled got around to it — which is never.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import initial_sync

    _configure(monkeypatch, enabled=True, dsn="")
    runtime = _FakeRuntime()

    result = await initial_sync(
        {},
        org_id=_ORG_A,
        project_ids=[],
        collection_id="44444444-4444-4444-4444-444444444444",
        runtime_factory=lambda _ctx: runtime,
    )

    assert result["status"] == "ok"
    assert runtime.initial == [(_ORG_A, "44444444-4444-4444-4444-444444444444")]


async def test_initial_sync_job_is_a_noop_when_the_sync_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A job already in the queue when the lever is pulled MUST NOT run.

    The flag is the rollback lever, and a lever that only stops NEW work leaves
    whatever is already queued running against the engine that was just turned
    off.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import initial_sync

    _configure(monkeypatch, enabled=False)

    result = await initial_sync(
        {},
        org_id=_ORG_A,
        project_ids=[],
        collection_id="55555555-5555-5555-5555-555555555555",
        runtime_factory=_refuse_to_build,
    )

    assert result["status"] == "disabled"


# --------------------------------------------------------------------------- #
# 4R review correction — C-8: no corpus of the tick is starved, and it shows
# --------------------------------------------------------------------------- #


async def test_the_sweep_tells_every_corpus_how_many_share_the_tick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The dispatch ceiling is GLOBAL, so the split has to be made by the sweep.

    `queue.depth()` counts the default queue — every tenant and every job type —
    so a per-corpus ceiling applied blindly lets the FIRST corpus of the fixed
    `ORDER BY drive_id` consume all of it and leaves every later one computing
    `budget = 0`, for ever, with this very summary reporting `ok`. The engine can
    divide the budget only if it is told how many corpora the tick has to serve;
    that number exists here and nowhere else.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)])

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.shares == [2, 2], "cada corpus tiene que saber entre cuantos se reparte"


async def test_the_sweep_summary_reports_what_each_corpus_dispatched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Starvation used to leave NO trace: the totals add up and look healthy.

    With only `drained`/`dispatched` aggregated, one corpus taking everything and
    the rest taking nothing produces exactly the same summary as a fair tick. The
    per-corpus breakdown is what makes the difference legible in
    `logs:worker-dev` without correlating log lines.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)])

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert result["per_corpus"] == [
        {"org_id": _ORG_A, "drive_id": _DRIVE_A, "drained": 2, "dispatched": 1},
        {"org_id": _ORG_B, "drive_id": _DRIVE_B, "drained": 2, "dispatched": 1},
    ]
