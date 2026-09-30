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

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from mobeats_kb.application.use_cases.sync_drive_corpus import (
    InitialSyncResult,
    SyncRunResult,
)
from mobeats_kb.ports.drive_sync_event_log_port import CorpusRunHealth
from mobeats_kb.ports.drive_sync_repository_port import CorpusLockUnavailable

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from mobeats_kb.ports.drive_sync_event_log_port import DriveSyncRun

_ORG_A = "11111111-1111-1111-1111-111111111111"
_ORG_B = "22222222-2222-2222-2222-222222222222"
_DRIVE_A = "0AAcorpusA"
_DRIVE_B = "0AAcorpusB"
_COLLECTION_A = "33333333-3333-3333-3333-333333333333"
_COLLECTION_B = "44444444-4444-4444-4444-444444444444"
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
        pending_initial: Sequence[tuple[str, str]] = (),
        events_emitted: int = 0,
        isolated: int = 0,
        streak: CorpusRunHealth | None = None,
        streak_error: Exception | None = None,
    ) -> None:
        self._corpora = list(corpora)
        self._isolated = isolated
        #: What `failure_streak` answers, or raises, and every `(org, drive)` it
        #: was asked for. The alert is only observable through these.
        self._streak = streak
        self._streak_error = streak_error
        self.streak_reads: list[tuple[str, str]] = []
        #: Las claves son un `drive_id`, un `collection_id`, o el NOMBRE de una
        #: de las dos consultas de arranque. SFV-002 necesita esas dos ultimas:
        #: el rescate y el barrido degradan distinto, y sin poder romper una
        #: sola de las dos no hay forma de mostrar la diferencia.
        self._raises = raises or {}
        self._pending_initial = list(pending_initial)
        self._events_emitted = events_emitted
        #: Los `run_id` que el BARRIDO acuno, en orden. Que el resumen lleve el
        #: mismo que el motor recibio es lo unico que hace joineable la tabla.
        self.run_ids: list[str] = []
        self.recorded: list[DriveSyncRun] = []
        #: El ORDEN en que el barrido pregunta cada cosa. El rescate tiene que
        #: correr ANTES del listado de corpus (C-1), y un doble que solo contara
        #: llamadas no podria distinguirlo.
        self.order: list[str] = []
        self.ran: list[tuple[str, str]] = []
        #: El reparto que el barrido le comunico a cada corpus (C-8). Sin este
        #: registro, "el techo global se divide" no seria observable en esta capa.
        self.shares: list[int] = []
        self.initial: list[tuple[str, str]] = []
        self.closed = False

    async def list_corpora(self) -> list[tuple[str, str]]:
        self.order.append("corpora")
        error = self._raises.get("list_corpora")
        if error is not None:
            raise error
        return list(self._corpora)

    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        self.order.append("initial")
        error = self._raises.get("list_pending_initial_syncs")
        if error is not None:
            raise error
        return list(self._pending_initial)

    async def run_corpus(
        self, org_id: str, drive_id: str, *, corpora_in_tick: int = 1, run_id: str
    ) -> SyncRunResult:
        self.ran.append((org_id, drive_id))
        self.shares.append(corpora_in_tick)
        self.run_ids.append(run_id)
        error = self._raises.get(drive_id)
        if error is not None:
            raise error
        return SyncRunResult(
            drained=2,
            dispatched=1,
            run_id=run_id,
            events_emitted=self._events_emitted,
            isolated=self._isolated,
        )

    async def run_initial(
        self, org_id: str, collection_id: str, *, run_id: str
    ) -> InitialSyncResult:
        self.initial.append((org_id, collection_id))
        self.run_ids.append(run_id)
        error = self._raises.get(collection_id)
        if error is not None:
            raise error
        return InitialSyncResult(listed=3, run_id=run_id, events_emitted=self._events_emitted)

    def events_emitted_so_far(self) -> int:
        """Lo que el motor lleva emitido. El doble lo devuelve siempre porque
        la propiedad que se mide es que el LLAMANTE lo lea, no que el motor lo
        cuente bien: eso ya lo fija `test_drive_sync_event_emission.py`."""
        return self._events_emitted

    async def record_run(self, run: DriveSyncRun) -> None:
        self.order.append(f"record:{run.outcome}")
        self.recorded.append(run)

    async def failure_streak(self, org_id: str, drive_id: str) -> CorpusRunHealth | None:
        self.order.append("streak")
        self.streak_reads.append((org_id, drive_id))
        if self._streak_error is not None:
            raise self._streak_error
        return self._streak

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


def test_the_drive_sync_cron_runs_on_the_published_schedule() -> None:
    """spec `api-endpoints` §la-bitacora-publica-la-frecuencia-del-sincronizador.

    The log screen publishes ``DRIVE_SYNC_CRON_MINUTES``; the cron MUST tick on
    exactly those minutes, or the screen would state a frequency the worker
    does not keep. Asserted against the symbol, not a literal.
    """
    from mobeats_kb.application.services.drive_sync_schedule import DRIVE_SYNC_CRON_MINUTES
    from mobeats_kb.infrastructure.adapters.queue.worker_settings import WorkerSettings
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    cron_job = next(j for j in WorkerSettings.cron_jobs if j.coroutine is run_drive_sync)

    assert set(cron_job.minute) == set(DRIVE_SYNC_CRON_MINUTES)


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

    # La comparacion es por IGUALDAD y no por inclusion a proposito: una clave
    # agregada sin pensar tiene que romper este test. `events_emitted` se sumo
    # en la correccion del review (U4), y este assert fue lo que lo dijo.
    # `isolated` (drive-sync-aislar-cambio-y-alertar) entro igual: a proposito.
    assert result["per_corpus"] == [
        {
            "org_id": _ORG_A,
            "drive_id": _DRIVE_A,
            "drained": 2,
            "dispatched": 1,
            "events_emitted": 0,
            "isolated": 0,
        },
        {
            "org_id": _ORG_B,
            "drive_id": _DRIVE_B,
            "drained": 2,
            "dispatched": 1,
            "events_emitted": 0,
            "isolated": 0,
        },
    ]


# --------------------------------------------------------------------------- #
# 4R review correction — C-1: the cron actually picks up a `pendiente` folder
# --------------------------------------------------------------------------- #


async def test_the_cron_runs_the_initial_sync_of_every_pending_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Three code paths promised a backstop that did not exist.

    The sweep did `list_corpora()` + `run_corpus()` and NOTHING else: nobody
    called `run_initial`, and no query selected collections by
    `drive_sync_state`. So "la carpeta queda pendiente y el cron la recoge" —
    written in the deferred-lock log, in the failed-enqueue handler and in two
    test docstrings — was false in all three.

    The worst of the three is the ORDINARY ROLLOUT SEQUENCE, and it is the next
    test: link a folder with the flag off, turn the flag on, and that folder
    never syncs.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        pending_initial=[(_ORG_A, _COLLECTION_A), (_ORG_B, _COLLECTION_B)],
    )

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.initial == [(_ORG_A, _COLLECTION_A), (_ORG_B, _COLLECTION_B)]
    assert result["initial_rescued"] == 2
    assert result["initial_listed"] == 6, "3 archivos por carpeta, segun el doble"


async def test_a_folder_linked_while_the_sync_was_off_is_rescued_without_any_cursor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LA SECUENCIA DE ROLLOUT, que es el caso que no tenia salida.

    Con `DRIVE_SYNC_ENABLED` apagado el `PUT` verifica el link, persiste la
    identidad y deja la carpeta `pendiente` — pero NO encola el job, asi que
    `run_initial_sync` nunca corre y el cursor del corpus nunca se crea. Cuando
    el flag se prende, `list_corpora()` —que barre `drive_sync_cursor`— devuelve
    la lista VACIA: no hay corpus que visitar y la carpeta no sincroniza jamas.

    Por eso el rescate NO puede colgarse de los cursores, y por eso corre ANTES
    del barrido: la sincronizacion inicial crea el cursor, asi que el corpus
    recien rescatado ya entra en el barrido de este mismo tick.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime([], pending_initial=[(_ORG_A, _COLLECTION_A)])

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.initial == [(_ORG_A, _COLLECTION_A)], (
        "sin cursor no hay corpus, y sin rescate la carpeta nunca sincroniza"
    )
    assert result["status"] == "ok"
    assert runtime.order.index("initial") < runtime.order.index("corpora"), (
        "el rescate va ANTES del barrido, para que el cursor que crea entre en este tick"
    )


async def test_one_failing_initial_sync_does_not_take_the_rest_of_the_tick_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Misma disciplina que el barrido de corpus, y por el mismo motivo.

    Una excepcion que escapara saltearia todas las carpetas siguientes Y todos
    los corpus, dejando a arq un cron fallido — o sea que una carpeta rota
    apagaria el sync de todos los tenants.
    """
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    _configure(monkeypatch)
    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        pending_initial=[(_ORG_A, _COLLECTION_A), (_ORG_B, _COLLECTION_B)],
        raises={_COLLECTION_A: RuntimeError("Drive contesto algo que nadie esperaba")},
    )

    result = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.initial == [(_ORG_A, _COLLECTION_A), (_ORG_B, _COLLECTION_B)]
    assert runtime.ran == [(_ORG_A, _DRIVE_A)], "el barrido de corpus corre igual"
    assert result["status"] == "failed"
    assert result["failed"] == 1
    assert runtime.closed is True


# --------------------------------------------------------------------------- #
# 4.9 — el resumen de corrida, en su PROPIA transaccion y al final
# --------------------------------------------------------------------------- #


async def test_run_row_reports_the_number_of_events_emitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """spec §retencion-sin-limite, pie 3: la corrida registra cuantos eventos emitio.

    Es la PRIMERA medicion de volumen que este repo va a tener: nadie midio
    todavia una carpeta real, y la discusion de retencion se reabre con ese
    numero o no se reabre con ninguno.

    Y el `run_id` de la fila es el MISMO que el barrido le paso al motor. Sin
    esa igualdad, el resumen y los eventos que resume no se pueden joinear, que
    es la unica razon por la que la columna existe.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], events_emitted=7)

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert resumen["status"] == "ok"
    (fila,) = runtime.recorded
    assert fila.kind == "corpus"
    assert fila.outcome == "ok"
    assert fila.org_id == _ORG_A
    assert fila.drive_id == _DRIVE_A
    assert fila.events_emitted == 7
    assert fila.drained == 2
    assert fila.dispatched == 1
    assert fila.run_id == runtime.run_ids[0], (
        "el resumen tiene que nombrar la MISMA corrida que emitio los eventos"
    )
    assert fila.finished_at is not None


async def test_a_locked_corpus_records_a_run_that_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`skipped_locked` y `failed` son dos cosas distintas, y la fila lo dice.

    Meter el lock tomado dentro de `failed` haria que un tick sano contara como
    una falla (D21: el cursor ES el mutex). Es ademas el unico test que ejerce
    ese valor del `CHECK` de `outcome`.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        raises={_DRIVE_A: CorpusLockUnavailable("otro corre")},
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert resumen["status"] == "ok", "un lock tomado no es un tick fallido"
    (fila,) = runtime.recorded
    assert fila.outcome == "skipped_locked"
    assert fila.error_code is None


async def test_a_failed_corpus_records_its_run_with_the_error_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Una corrida que exploto igual emitio eventos, y su resumen los correlaciona.

    Por eso el `run_id` lo acuna el BARRIDO y no el motor: uno acunado despues
    del fallo apuntaria a ningun evento, y la fila `failed` seria un registro de
    que algo paso sin ninguna forma de ver que.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: RuntimeError("boom")})

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert resumen["status"] == "failed"
    (fila,) = runtime.recorded
    assert fila.outcome == "failed"
    assert fila.error_code == "RuntimeError"
    assert fila.run_id == runtime.run_ids[0]


async def test_the_initial_rescue_records_a_run_of_its_own_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El listado inicial y el tick de corpus son DOS corridas con contadores distintos.

    `listed` solo tiene sentido en una; `drained`/`dispatched` solo en la otra.
    Promediarlas en una sola clase de fila haria ilegible la unica tabla donde
    se puede ver cuanto cuesta vincular una carpeta.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(pending_initial=[(_ORG_A, _COLLECTION_A)], events_emitted=5)

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (fila,) = runtime.recorded
    assert fila.kind == "initial"
    assert fila.collection_id == _COLLECTION_A
    assert fila.listed == 3
    assert fila.events_emitted == 5
    assert fila.outcome == "ok"


# --------------------------------------------------------------------------- #
# 4.10 (SFV-002) — cada consulta de arranque degrada POR SEPARADO
# --------------------------------------------------------------------------- #


async def test_sweep_continues_when_listing_pending_initial_syncs_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SFV-002: el rescate y el barrido degradan distinto, asi que van por separado.

    El caso obvio es codigo desplegado antes de `alembic upgrade head`: la
    consulta del rescate revienta, y hoy eso aborta el tick ENTERO — ningun
    corpus corre, con el sync aparentemente sano. Un `except` unico alrededor de
    las dos consultas tampoco sirve: dejaria de correr el barrido por un fallo
    que no lo toca.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        raises={"list_pending_initial_syncs": RuntimeError("relation does not exist")},
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.ran == [(_ORG_A, _DRIVE_A)], "el barrido tiene que correr igual"
    assert resumen["status"] == "failed", "degradar no es fingir que salio bien"
    assert resumen["dispatched"] == 1
    assert runtime.closed is True


async def test_sweep_returns_failed_without_propagating_when_listing_corpora_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La otra mitad, y la que ademas mata DOS mutantes.

    Quitar el `except` propaga y arq ve un cron fallido; quitar la inicializacion
    de `corpora` ANTES del `try` deja un `UnboundLocalError` en el `return`, que
    es un fallo distinto disfrazado del mismo. Los dos mueren por esta asercion.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        pending_initial=[(_ORG_A, _COLLECTION_A)],
        raises={"list_corpora": RuntimeError("relation does not exist")},
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert resumen["status"] == "failed"
    assert resumen["corpora"] == 0, "sin la ligadura previa esto es un UnboundLocalError"
    assert resumen["initial_rescued"] == 1, "el rescate SI corrio, y se cuenta"
    assert runtime.ran == []
    assert runtime.closed is True


# --------------------------------------------------------------------------- #
# Correccion del review, U3 — `except Exception` NO atrapa la cancelacion
# --------------------------------------------------------------------------- #


async def test_a_cancelled_initial_rescue_still_records_its_run_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`asyncio.CancelledError` hereda de `BaseException`.

    O sea que `except Exception` no la ve NUNCA, este donde este. El rescate del
    cron corre dentro de `cron(..., timeout=600)`, asi que el disparador es real
    y no hipotetico: hoy una cancelacion ahi se lleva puesto el resto del
    barrido del tick y no deja ni la fila que diga que paso.

    La fila se escribe BEST-EFFORT y la excepcion PROPAGA: tragarla convertiria
    un tick cancelado en uno exitoso, y la contabilidad de cancelacion de arq y
    de asyncio se apoya en que vuelva a subir.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        pending_initial=[(_ORG_A, _COLLECTION_A)],
        raises={_COLLECTION_A: asyncio.CancelledError()},
    )

    with pytest.raises(asyncio.CancelledError):
        await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert len(runtime.recorded) == 1, (
        "una cancelacion no dejo ninguna fila de resumen: `except Exception` no la ve, "
        f"asi que la corrida desaparece sin rastro. Filas: {runtime.recorded!r}"
    )
    (fila,) = runtime.recorded
    assert fila.kind == "initial"
    assert fila.outcome == "failed"
    assert fila.error_code == "CancelledError"
    assert fila.run_id == runtime.run_ids[0], (
        "sin el `run_id` que el barrido acuno, la fila no correlaciona con los "
        "eventos que esa corrida SI alcanzo a emitir"
    )
    assert runtime.closed is True, "los adaptadores se cierran igual"


async def test_a_cancelled_corpus_still_records_its_run_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Misma forma, el otro lazo. Un delta parcial dejaria el corpus tapado."""
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: asyncio.CancelledError()})

    with pytest.raises(asyncio.CancelledError):
        await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert len(runtime.recorded) == 1, (
        "una cancelacion no dejo ninguna fila de resumen: `except Exception` no la ve, "
        f"asi que la corrida desaparece sin rastro. Filas: {runtime.recorded!r}"
    )
    (fila,) = runtime.recorded
    assert fila.kind == "corpus"
    assert fila.outcome == "failed"
    assert fila.error_code == "CancelledError"
    assert runtime.closed is True


async def test_a_cancelled_initial_sync_job_still_records_its_run_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El job `initial_sync` corre con `job_timeout = 1800`, asi que su
    cancelacion es la mas probable de las tres."""
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import initial_sync

    runtime = _FakeRuntime(raises={_COLLECTION_A: asyncio.CancelledError()})

    with pytest.raises(asyncio.CancelledError):
        await initial_sync(
            {},
            org_id=_ORG_A,
            project_ids=[_COLLECTION_A],
            collection_id=_COLLECTION_A,
            runtime_factory=lambda _ctx: runtime,
        )

    assert len(runtime.recorded) == 1, (
        "una cancelacion no dejo ninguna fila de resumen: `except Exception` no la ve, "
        f"asi que la corrida desaparece sin rastro. Filas: {runtime.recorded!r}"
    )
    (fila,) = runtime.recorded
    assert fila.kind == "initial"
    assert fila.outcome == "failed"
    assert fila.error_code == "CancelledError"
    assert runtime.closed is True


# --------------------------------------------------------------------------- #
# Correccion del review, U4 — `events_emitted` tenia cero consumidores y mentia
# --------------------------------------------------------------------------- #


async def test_a_failed_corpus_records_the_events_it_did_emit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`events_emitted = 0` en una corrida fallida es un valor FALSO persistido.

    D3 apoya en esa columna su disparador de reapertura de la retencion —"una
    sola corrida con `events_emitted > 50.000"— y el caso alcanzable y mas caro
    es justo el que lo ponia en cero: un listado inicial grande que revienta a
    mitad **despues** de emitir un evento por archivo. Esa es la rafaga que la
    señal existe para detectar, y la tabla es append-only sin purga, asi que
    nadie puede corregir la fila despues.

    `drained` y `dispatched` SI quedan en cero, y eso sigue siendo una semantica
    declarada: el motor levanto antes de devolverlos y esta capa no los tiene.
    `events_emitted` es distinto porque el contador vive en el motor y se puede
    leer aunque haya levantado.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: RuntimeError("boom")}, events_emitted=137
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (fila,) = runtime.recorded
    assert fila.outcome == "failed"
    assert fila.events_emitted == 137, (
        "la corrida emitio 137 eventos antes de levantar y la fila dice "
        f"{fila.events_emitted}: el disparador de D3 no se puede disparar nunca"
    )
    assert (fila.drained, fila.dispatched) == (0, 0), (
        "esos dos SI son cero por semantica declarada: el motor levanto antes de devolverlos"
    )


async def test_a_failed_initial_rescue_records_the_events_it_did_emit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La misma propiedad en el otro lazo, que es el que mas eventos emite:
    el listado inicial emite UN evento por archivo."""
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        pending_initial=[(_ORG_A, _COLLECTION_A)],
        raises={_COLLECTION_A: RuntimeError("boom")},
        events_emitted=9,
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (fila,) = runtime.recorded
    assert fila.outcome == "failed"
    assert fila.events_emitted == 9


async def test_the_tick_summary_reports_the_events_it_emitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La señal tiene que tener UN consumidor, y el resumen del cron es el unico
    que llega al log del worker sin abrir una consulta.

    Un barrido de `drive_sync_runs` devolvia solo la migracion, el adaptador que
    escribe, el docstring del puerto, tests y documentos: ni un endpoint, ni una
    consulta, ni un lector. Una columna que nadie lee no sostiene la decision de
    retencion que se apoya en ella.

    Va tambien POR CORPUS, por el mismo motivo que `drained`/`dispatched` (C-8):
    un corpus que emite la rafaga entera y el resto nada da el mismo total que
    un tick parejo.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)], pending_initial=[(_ORG_A, _COLLECTION_A)], events_emitted=4
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert resumen["events_emitted"] == 4
    assert resumen["initial_events_emitted"] == 4, (
        "el rescate va por separado, mismo motivo que `initial_listed` (C-1): "
        "el listado inicial emite un evento por archivo, asi que sumarlo al "
        "barrido esconderia justo la rafaga que D3 quiere ver"
    )
    (corpus,) = resumen["per_corpus"]
    assert corpus["events_emitted"] == 4


# --------------------------------------------------------------------------- #
# drive-sync-aislar-cambio-y-alertar — isolated changes and the failure streak
# --------------------------------------------------------------------------- #

_WORKER_LOGGER = "mobeats_kb.worker.drive_sync"
_FAILING_SINCE = datetime(2026, 9, 30, 9, 5, tzinfo=UTC)
_HELD_SINCE = datetime(2026, 9, 30, 8, 5, tzinfo=UTC)


def _health(consecutive_failures: int, held_runs: int = 0) -> CorpusRunHealth:
    return CorpusRunHealth(
        drive_id=_DRIVE_A,
        collection_ids=(),
        consecutive_failures=consecutive_failures,
        failing_since=_FAILING_SINCE if consecutive_failures else None,
        last_error_code="RuntimeError" if consecutive_failures else None,
        last_run_id="55555555-5555-5555-5555-555555555555",
        last_run_at=_FAILING_SINCE,
        last_outcome="failed" if consecutive_failures else "ok",
        held_runs=held_runs,
        cursor_held_since=_HELD_SINCE if held_runs else None,
    )


def _alerts(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.getMessage().startswith("drive_sync_consecutive_failures")
    ]


async def test_a_successful_corpus_run_records_isolated_changes_as_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The ``ok`` summary row carries the run's isolated changes in ``skipped``."""
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], isolated=3)

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (fila,) = runtime.recorded
    assert fila.outcome == "ok"
    assert fila.skipped == 3
    assert resumen["per_corpus"][0]["isolated"] == 3


async def test_a_failed_corpus_run_records_zero_skipped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ``failed`` row records ``skipped = 0``: declared semantics, like ``drained``.

    The engine raised, so this layer never saw its isolated count. The fake
    reports emitted events, so a row that took ``skipped`` from any counter the
    runtime still holds would not be 0.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        raises={_DRIVE_A: RuntimeError("boom")},
        isolated=3,
        events_emitted=7,
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (fila,) = runtime.recorded
    assert fila.outcome == "failed"
    assert fila.skipped == 0
    assert fila.events_emitted == 7, "non-vacuity: the runtime did have a counter to read"


async def test_consecutive_failures_log_fires_from_the_second_failed_run(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The second failed run in a row logs ONE ERROR, after its own summary row."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: RuntimeError("boom")}, streak=_health(2)
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (alert,) = _alerts(caplog)
    assert alert.levelno == logging.ERROR
    message = alert.getMessage()
    for fragment in (
        f"org_id={_ORG_A}",
        f"drive_id={_DRIVE_A}",
        "consecutive_failures=2",
        f"failing_since={_FAILING_SINCE}",
        "last_error_code=RuntimeError",
    ):
        assert fragment in message, (fragment, message)
    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)]
    assert runtime.order.index("record:failed") < runtime.order.index("streak"), (
        "the streak MUST be read after the failed row is written, or it misses this run"
    )


async def test_consecutive_failures_log_stays_quiet_on_the_first_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """One failed run is below the shared threshold: the streak is read, nothing is logged."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: RuntimeError("boom")}, streak=_health(1)
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)], "non-vacuity: the streak was read"
    assert _alerts(caplog) == []


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(CorpusLockUnavailable("otro corre"), id="skipped_locked"),
        pytest.param(asyncio.CancelledError(), id="cancelled"),
    ],
)
async def test_the_streak_is_never_read_after_a_skipped_locked_or_cancelled_run(
    monkeypatch: pytest.MonkeyPatch, error: BaseException | None
) -> None:
    """A held lock and a cancel never read the run health.

    An ``ok`` run DOES read it since correction RESILIENCE-001 (for the held
    cursor), and never logs the failure streak: see
    ``test_consecutive_failures_log_never_fires_after_an_ok_run``.
    """
    _configure(monkeypatch)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    raises: dict[str, Any] = {} if error is None else {_DRIVE_A: error}
    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], raises=raises, streak=_health(5))

    if isinstance(error, asyncio.CancelledError):
        with pytest.raises(asyncio.CancelledError):
            await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)
    else:
        await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert len(runtime.recorded) == 1, "non-vacuity: the run did reach its summary row"
    assert runtime.streak_reads == []


async def test_a_failing_streak_read_never_aborts_the_tick(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A health read that raises is logged with its trace, and the next corpus still runs."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)],
        raises={_DRIVE_A: RuntimeError("boom")},
        streak_error=RuntimeError("health read failed"),
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.ran == [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)]
    assert resumen["failed"] == 1
    assert runtime.closed is True
    traced = [
        record
        for record in caplog.records
        if record.exc_info is not None
        and "health read failed" in str(record.exc_info[1])
        # The ok run of drive B reads the health too (RESILIENCE-001), and it
        # fails the same way; this test is about the FAILED run's read.
        and f"drive_id={_DRIVE_A}" in record.getMessage()
    ]
    assert len(traced) == 1, "the failed read MUST reach the log with its traceback"
    assert traced[0].getMessage().startswith("drive_sync_failure_streak_unreadable")
    assert _alerts(caplog) == [], "a failed read is not an alert"


async def test_the_production_runtime_reads_no_streak_with_the_event_log_disabled(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """With the log off there is no streak to read: ``None``, and no repository is built.

    The runtime is built without ``__init__`` because that constructor opens the
    Drive adapter and the queue, and neither takes part in this decision.
    """
    _configure(monkeypatch)
    monkeypatch.setenv("DRIVE_SYNC_EVENT_LOG_ENABLED", "false")
    from mobeats_kb.api import settings as settings_mod
    from mobeats_kb.infrastructure.workers.sync_drive import _ProductionRuntime, run_drive_sync

    settings_mod.get_settings.cache_clear()
    production = object.__new__(_ProductionRuntime)
    production._settings = settings_mod.get_settings()

    def _refuse() -> Any:
        raise AssertionError("the disabled log MUST NOT build its repository")

    monkeypatch.setattr(production, "_event_log_repository", _refuse)

    assert await production.failure_streak(_ORG_A, _DRIVE_A) is None

    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], raises={_DRIVE_A: RuntimeError("boom")})
    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)
    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)]
    assert _alerts(caplog) == [], "no streak means nothing to alert on"


# --------------------------------------------------------------------------- #
# Correction RESILIENCE-001 — the held cursor is logged after an ok run
# --------------------------------------------------------------------------- #


def _held_alerts(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.getMessage().startswith("drive_sync_cursor_held_too_long")
    ]


async def test_held_cursor_log_fires_after_an_ok_run_at_four_held_runs(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Four ``ok`` runs without the cursor moving: ONE ERROR, after the ok row."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], streak=_health(0, held_runs=4))

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    (alert,) = _held_alerts(caplog)
    assert alert.levelno == logging.ERROR
    message = alert.getMessage()
    for fragment in (
        "held_runs=4",
        f"since={_HELD_SINCE}",
        f"org_id={_ORG_A}",
        f"drive_id={_DRIVE_A}",
    ):
        assert fragment in message, (fragment, message)
    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)]
    assert runtime.order.index("record:ok") < runtime.order.index("streak"), (
        "the health MUST be read after the ok row is written, or it misses this run"
    )
    assert _alerts(caplog) == [], "a held cursor is not a failure streak"


async def test_held_cursor_log_stays_quiet_at_three_held_runs(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Three is a normal in-flight deferral: read, and nothing logged."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], streak=_health(0, held_runs=3))

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)], "non-vacuity: the health was read"
    assert _held_alerts(caplog) == []


async def test_held_cursor_log_never_fires_after_a_failed_run(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """After a FAILED run only the streak rule speaks, however many runs are held."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A)],
        raises={_DRIVE_A: RuntimeError("boom")},
        streak=_health(1, held_runs=9),
    )

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)], "non-vacuity: the health was read"
    assert _held_alerts(caplog) == []


async def test_consecutive_failures_log_never_fires_after_an_ok_run(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """An ok run reads the health for the held cursor, and never logs the streak."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], streak=_health(5))

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.streak_reads == [(_ORG_A, _DRIVE_A)]
    assert _alerts(caplog) == []


async def test_a_failing_health_read_after_an_ok_run_never_aborts_the_tick(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The ok-run read swallows and logs like the failed-run one; the next corpus runs."""
    _configure(monkeypatch)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    from mobeats_kb.infrastructure.workers.sync_drive import run_drive_sync

    runtime = _FakeRuntime(
        [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)],
        streak_error=RuntimeError("health read failed"),
    )

    resumen = await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert runtime.ran == [(_ORG_A, _DRIVE_A), (_ORG_B, _DRIVE_B)]
    assert resumen["failed"] == 0
    assert [run.outcome for run in runtime.recorded] == ["ok", "ok"]
    traced = [
        record
        for record in caplog.records
        if record.exc_info is not None and "health read failed" in str(record.exc_info[1])
    ]
    assert len(traced) == 2, "each failed read MUST reach the log with its traceback"
    assert _held_alerts(caplog) == []


async def test_held_cursor_log_is_silent_with_the_event_log_disabled(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """With the log off the production health read answers ``None``: nothing to alert on."""
    _configure(monkeypatch)
    monkeypatch.setenv("DRIVE_SYNC_EVENT_LOG_ENABLED", "false")
    from mobeats_kb.api import settings as settings_mod
    from mobeats_kb.infrastructure.workers.sync_drive import _ProductionRuntime, run_drive_sync

    settings_mod.get_settings.cache_clear()
    production = object.__new__(_ProductionRuntime)
    production._settings = settings_mod.get_settings()

    def _refuse() -> Any:
        raise AssertionError("the disabled log MUST NOT build its repository")

    monkeypatch.setattr(production, "_event_log_repository", _refuse)
    caplog.set_level(logging.DEBUG, logger=_WORKER_LOGGER)
    runtime = _FakeRuntime([(_ORG_A, _DRIVE_A)], streak=_health(0, held_runs=9))
    monkeypatch.setattr(runtime, "failure_streak", production.failure_streak)

    await run_drive_sync({}, runtime_factory=lambda _ctx: runtime)

    assert [run.outcome for run in runtime.recorded] == ["ok"]
    assert _held_alerts(caplog) == []
