"""Unit: one failing Drive change is isolated instead of aborting the corpus run.

Change ``drive-sync-aislar-cambio-y-alertar``, design D1-D6 and its isolation
matrix; spec ``drive-sync``
§un-cambio-de-archivo-que-falla-se-aisla-sin-abortar-la-corrida.

Before this change any ``DriveError`` raised while draining ONE change aborted
the whole run: the cursor never advanced, the same change came back every tick,
and the dispatch never ran. The engine now classifies Drive errors at exactly
two call sites -- the file's own ``get_file`` (stage ``fetch``) and
``_attribute`` (stage ``attribution``) -- and the outcome depends on whether the
file is tracked:

==============  ======================  ==================  ==================  ==========================
stage           error                   tracked, live       tracked, tombstone  untracked
==============  ======================  ==================  ==================  ==========================
fetch           DriveCredentialError    raise               raise               raise
fetch           other DriveError        removal verdict     ignored             Unavailable -> hold, else isolate
attribution     DriveCredentialError    raise               raise               raise
attribution     other DriveError        undetermined+hold   tombstoned_skipped  Unavailable -> hold, else isolate
==============  ======================  ==================  ==================  ==========================

Every test here names the branch it pins, so a mutant of one branch turns
exactly its test red (tasks 2.8).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest

from mobeats_kb.application.services.drive_file_transitions import REMOVED_STATE
from mobeats_kb.application.services.drive_sync_events import (
    ISOLATION_DIAGNOSTICS,
    REMOVAL_DIAGNOSTICS,
)
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveCredentialError,
    DriveError,
    DriveNotFound,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from tests.support.drive_sync_doubles import (
    COLLECTION,
    DRIVE,
    LINKED_FOLDER,
    ORG,
    FakeDrive,
    FakeEventLog,
    FakeQueue,
    FakeSearch,
    FakeSourceWriter,
    FakeSyncRepository,
    build_use_case,
    doc,
    folder,
    seed_cursor,
    seed_linked_folder,
)

if TYPE_CHECKING:
    from mobeats_kb.application.use_cases.sync_drive_corpus import (
        SyncDriveCorpusUseCase,
        SyncRunResult,
    )

SOURCE_ID = "44444444-4444-4444-4444-444444444444"
FOREIGN_FOLDER = "folder-ajena"

#: What a real `DriveError` carries: up to 300 bytes of Google's response body,
#: verbatim (`HttpDriveAdapter._translate`). It must reach the server log and
#: NEVER the published `message`.
GOOGLE_BODY = (
    '{"error":{"code":404,"message":"File not found: f1. Contact '
    'sre-interno@cliente.example","errors":[{"reason":"notFound"}]}}'
)


class _World:
    """One corpus with a cursor at ``t0`` and one linked folder, plus its doubles."""

    def __init__(self, repository: FakeSyncRepository | None = None) -> None:
        self.repository = repository or FakeSyncRepository()
        seed_cursor(self.repository)
        seed_linked_folder(self.repository)
        self.drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
        self.log = FakeEventLog()
        self.queue = FakeQueue()
        self.writer = FakeSourceWriter()
        self.search = FakeSearch()

    def feed(self, *changes: DriveChange) -> None:
        self.drive.pages = [ChangePage(changes=changes, new_start_page_token="t1")]

    def track(self, file_id: str = "f1", *, state: str = "ingested") -> None:
        """A Drive source already ingested, and the state row that tracks it."""
        self.writer.add_drive(SOURCE_ID, collection_id=COLLECTION)
        self.repository.file_states[(ORG, DRIVE, file_id)] = DriveFileState(
            org_id=ORG,
            drive_id=DRIVE,
            file_id=file_id,
            collection_id=COLLECTION,
            state=state,
            relative_path="Confidencial/acuerdo.docx",
            source_id=SOURCE_ID,
            content_hash="hash-de-la-ingesta",
        )

    def use_case(self) -> SyncDriveCorpusUseCase:
        return build_use_case(
            drive=self.drive,
            repository=self.repository,
            queue=self.queue,
            writer=self.writer,
            search=self.search,
            event_log=self.log,
        )

    async def run(self) -> SyncRunResult:
        return await self.use_case().run(ORG, DRIVE)

    @property
    def cursor(self) -> str:
        return self.repository.cursors[(ORG, DRIVE)].page_token

    def state(self, file_id: str = "f1") -> DriveFileState | None:
        return self.repository.file_states.get((ORG, DRIVE, file_id))


def _own_fetch(file_id: str = "f1") -> DriveChange:
    """A change WITHOUT the file, so the engine has to ask Drive for it."""
    return DriveChange(file_id=file_id, removed=False)


def _with_file(file_id: str = "f1", *, parent: str = LINKED_FOLDER) -> DriveChange:
    """A change that carries the file; only its attribution can fail."""
    return DriveChange(file_id=file_id, removed=False, file=doc(file_id, parent=parent))


def _deferred_warnings(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [
        record
        for record in caplog.records
        if record.getMessage().startswith("drive_sync_change_deferred")
    ]


# --------------------------------------------------------------------------- #
# Untracked: isolate a permanent error, hold on a transient one
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_untracked_own_fetch_failure_is_isolated_and_the_cursor_advances() -> None:
    """A permanent error on an untracked file's own fetch: the run is ``ok`` and moves on."""
    world = _World()
    world.feed(_own_fetch())
    world.drive.errors["f1"] = DriveNotFound("404 notFound")

    result = await world.run()

    assert world.cursor == "t1", "an isolated change MUST NOT hold the cursor"
    (isolated,) = world.log.of("change_isolated")
    assert isolated.file_id == "f1"
    assert isolated.payload["stage"] == "fetch"
    assert isolated.payload["error_class"] == "DriveNotFound"
    assert "file_name" not in isolated.payload, (
        "no Drive file and no state row: the name is omitted, never the file_id"
    )
    assert result.isolated == 1
    assert world.state() is None, "an isolated untracked file leaves no state row"
    assert "cursor_held" not in world.log.codes


@pytest.mark.asyncio
async def test_untracked_attribution_failure_is_isolated_with_its_file_name() -> None:
    """The file arrived; its parent folder did not resolve. Isolated, WITH its Drive name."""
    world = _World()
    world.feed(_with_file(parent=FOREIGN_FOLDER))
    world.drive.errors[FOREIGN_FOLDER] = DriveNotFound("404 notFound")

    result = await world.run()

    assert world.cursor == "t1"
    (isolated,) = world.log.of("change_isolated")
    assert isolated.payload == {
        "file_name": "acuerdo.docx",
        "stage": "attribution",
        "error_class": "DriveNotFound",
    }
    assert result.isolated == 1
    assert world.state() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["fetch", "attribution"])
async def test_untracked_unavailable_holds_the_cursor_without_isolating(
    stage: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A transient error must not drop a file (D6): hold the cursor, emit no file event."""
    caplog.set_level(logging.DEBUG)
    world = _World()
    if stage == "fetch":
        world.feed(_own_fetch())
        world.drive.errors["f1"] = DriveUnavailable("503 backendError")
    else:
        world.feed(_with_file(parent=FOREIGN_FOLDER))
        world.drive.errors[FOREIGN_FOLDER] = DriveUnavailable("503 backendError")

    result = await world.run()

    assert world.cursor == "t0", "a transient error MUST hold the cursor"
    assert "change_isolated" not in world.log.codes
    assert "cursor_held" in world.log.codes
    assert result.isolated == 0
    warnings = _deferred_warnings(caplog)
    assert [record.levelno for record in warnings] == [logging.WARNING], (
        f"exactly one WARNING drive_sync_change_deferred, got {warnings!r}"
    )


# --------------------------------------------------------------------------- #
# Tracked: the own fetch keeps going through the removal verdict
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_tracked_own_fetch_not_found_goes_through_the_removal_verdict() -> None:
    """A 404 on a TRACKED file's own fetch is the file being gone: the verdict cuts it."""
    world = _World()
    world.track()
    world.feed(_own_fetch())
    world.drive.errors["f1"] = DriveNotFound("404 notFound")

    result = await world.run()

    assert "removed_in_drive" in world.log.codes
    state = world.state()
    assert state is not None
    assert state.state == REMOVED_STATE
    assert world.writer.chunk_cuts == [SOURCE_ID]
    assert "change_isolated" not in world.log.codes
    assert result.isolated == 0
    assert world.cursor == "t1"


@pytest.mark.asyncio
async def test_tracked_own_fetch_access_denied_records_access_lost() -> None:
    """A 403 on a tracked file records ``access_lost`` and cuts nothing (R1)."""
    world = _World()
    world.track()
    world.feed(_own_fetch())
    world.drive.errors["f1"] = DriveAccessDenied("403 forbidden")

    await world.run()

    (lost,) = world.log.of("access_lost")
    assert lost.message == REMOVAL_DIAGNOSTICS["access_lost"]
    state = world.state()
    assert state is not None
    assert state.state == "access_lost"
    assert world.writer.chunk_cuts == [], "access lost MUST NOT cut content"
    assert world.search.deleted_terms == []
    assert "change_isolated" not in world.log.codes


@pytest.mark.asyncio
async def test_tombstoned_own_fetch_failure_is_ignored() -> None:
    """A tombstone whose own fetch fails: nothing re-decides it, nothing is isolated."""
    world = _World()
    world.track(state="tombstoned")
    world.feed(_own_fetch())
    world.drive.errors["f1"] = DriveNotFound("404 notFound")

    result = await world.run()

    assert world.log.codes == [], world.log.codes
    state = world.state()
    assert state is not None
    assert state.state == "tombstoned"
    assert result.isolated == 0
    assert world.cursor == "t1"


# --------------------------------------------------------------------------- #
# Tracked: a failed attribution is never a cut (D3)
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_tracked_attribution_parent_not_found_is_undetermined_and_never_cuts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A 404 on a PARENT says nothing about the file: undetermined, hold, keep the chunks.

    Routing this to the removal verdict (the rejected alternative of D3) reads
    the 404 as GONE and cuts a live document out of retrieval (R1).
    """
    caplog.set_level(logging.DEBUG)
    world = _World()
    world.track()
    world.feed(_with_file())
    world.drive.errors[LINKED_FOLDER] = DriveNotFound("404 notFound")

    result = await world.run()

    (undetermined,) = world.log.of("undetermined")
    assert undetermined.message == REMOVAL_DIAGNOSTICS["undetermined"]
    assert undetermined.file_id == "f1"
    assert world.cursor == "t0", "the decision is postponed, so the cursor MUST hold"
    state = world.state()
    assert state is not None
    assert state.state == "ingested", "the state MUST NOT move"
    assert world.writer.chunk_cuts == [], "a parent's 404 MUST NOT cut the file"
    assert world.search.deleted_terms == []
    assert "removed_in_drive" not in world.log.codes
    assert "change_isolated" not in world.log.codes
    assert result.isolated == 0
    assert len(_deferred_warnings(caplog)) == 1


@pytest.mark.asyncio
async def test_tombstoned_attribution_failure_emits_tombstoned_skipped() -> None:
    """A tombstone is ignored whatever its attribution says; the cursor moves on."""
    world = _World()
    world.track(state="tombstoned")
    world.feed(_with_file())
    world.drive.errors[LINKED_FOLDER] = DriveNotFound("404 notFound")

    result = await world.run()

    assert world.log.codes == ["tombstoned_skipped"], world.log.codes
    assert world.cursor == "t1"
    assert result.isolated == 0


@pytest.mark.asyncio
async def test_removed_signal_reattribution_failure_is_undetermined() -> None:
    """``removed`` + 200 re-attributes the file; that attribution failing is undetermined (D2)."""
    world = _World()
    world.track()
    world.drive.files["f1"] = doc("f1")
    world.feed(DriveChange(file_id="f1", removed=True))
    world.drive.errors[LINKED_FOLDER] = DriveNotFound("404 notFound")

    await world.run()

    assert world.log.codes == ["undetermined", "cursor_held"], world.log.codes
    assert world.cursor == "t0"
    state = world.state()
    assert state is not None
    assert state.state == "ingested"
    assert world.writer.chunk_cuts == []


# --------------------------------------------------------------------------- #
# What still fails the run
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage", "tracked"),
    [
        pytest.param("fetch", False, id="fetch-untracked"),
        pytest.param("fetch", True, id="fetch-tracked"),
        pytest.param("attribution", False, id="attribution-untracked"),
        pytest.param("attribution", True, id="attribution-tracked"),
    ],
)
async def test_credential_error_in_either_stage_still_fails_the_run(
    stage: str, tracked: bool
) -> None:
    """A broken credential is the corpus's problem, not one file's: the run fails (D5)."""
    world = _World()
    if tracked:
        world.track()
    if stage == "fetch":
        world.feed(_own_fetch())
        world.drive.errors["f1"] = DriveCredentialError("401 invalid_grant")
    else:
        world.feed(_with_file())
        world.drive.errors[LINKED_FOLDER] = DriveCredentialError("401 invalid_grant")

    with pytest.raises(DriveCredentialError):
        await world.run()

    assert world.cursor == "t0"
    assert "change_isolated" not in world.log.codes
    assert "undetermined" not in world.log.codes


class _BrokenRepository(FakeSyncRepository):
    """A repository that fails INSIDE the attribution walk, where the new guard sits."""

    async def find_collection_for_linked_folder(self, org_id: str, folder_id: str) -> str | None:
        raise RuntimeError("connection reset by the database")


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["fetch", "attribution"])
async def test_a_non_drive_error_in_a_change_still_aborts_the_drain(stage: str) -> None:
    """Only Drive errors are classified (D1): anything else still aborts the run.

    Each stage raises its non-Drive error from INSIDE the guarded call, so a
    guard widened to ``except Exception`` would swallow it and turn this red.
    """
    if stage == "fetch":
        world = _World()
        world.feed(_own_fetch())
        world.drive.errors["f1"] = RuntimeError("the transport leaked a raw error")
    else:
        world = _World(_BrokenRepository())
        world.feed(_with_file())

    with pytest.raises(RuntimeError):
        await world.run()

    assert world.cursor == "t0"
    assert "change_isolated" not in world.log.codes


# --------------------------------------------------------------------------- #
# The published diagnostic, the dispatch, and the per-run count
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["fetch", "attribution"])
async def test_change_isolated_publishes_the_closed_diagnostic_never_the_drive_body(
    stage: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The ``message`` is the stage's closed-set copy; Google's body goes to the log only."""
    caplog.set_level(logging.DEBUG)
    world = _World()
    error = DriveError(GOOGLE_BODY)
    if stage == "fetch":
        world.feed(_own_fetch())
        world.drive.errors["f1"] = error
    else:
        world.feed(_with_file(parent=FOREIGN_FOLDER))
        world.drive.errors[FOREIGN_FOLDER] = error

    await world.run()

    (isolated,) = world.log.of("change_isolated")
    assert isolated.message == ISOLATION_DIAGNOSTICS[stage]
    assert isolated.collection_id is None, "the file is not attributed"
    assert isolated.payload["error_class"] == "DriveError"
    published = [isolated.message, *(str(value) for value in isolated.payload.values())]
    for fragment in ("sre-interno@cliente.example", "File not found", "notFound"):
        assert all(fragment not in text for text in published), (fragment, published)
    logged = [
        record
        for record in caplog.records
        if record.getMessage().startswith("drive_sync_change_isolated")
    ]
    assert [record.levelno for record in logged] == [logging.ERROR]
    assert GOOGLE_BODY in logged[0].getMessage(), "the full error belongs in the server log"


@pytest.mark.asyncio
async def test_isolated_changes_do_not_block_dispatch() -> None:
    """An isolated change and a file to dispatch in the same run: the file is dispatched."""
    world = _World()
    nuevo = doc("f2", "informe.docx")
    world.drive.files["f2"] = nuevo
    world.drive.content["f2"] = b"contenido"
    world.feed(_own_fetch("f1"), DriveChange(file_id="f2", removed=False, file=nuevo))
    world.drive.errors["f1"] = DriveNotFound("404 notFound")

    result = await world.run()

    assert result.isolated == 1
    assert result.dispatched == 1
    assert [payload["config"]["file_id"] for _, payload in world.queue.enqueued] == ["f2"]


@pytest.mark.asyncio
async def test_isolated_count_resets_per_run() -> None:
    """The count belongs to ONE run: the next run of the same engine starts at zero."""
    world = _World()
    world.feed(_own_fetch())
    world.drive.errors["f1"] = DriveNotFound("404 notFound")
    use_case = world.use_case()

    first = await use_case.run(ORG, DRIVE)
    second = await use_case.run(ORG, DRIVE)

    assert first.isolated == 1
    assert second.isolated == 0
