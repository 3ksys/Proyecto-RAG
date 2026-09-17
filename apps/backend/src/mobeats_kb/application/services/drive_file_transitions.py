"""Las DECISIONES de la maquina de estados de Drive, sin efectos (D9/D10/D26).

WHY THIS IS ITS OWN MODULE, AND WHY IT IS PURE
-----------------------------------------------
Two decisions in this cycle can destroy or over-expose a corpus, and both are
one boolean wide:

- a ``removed`` signal from the feed means GONE, ACCESS LOST or NOTHING YET;
- an attributed collection that changed means SUSPEND, and one that came back
  means LIFT.

Everything around them is I/O — Drive calls, upserts, an OpenSearch purge. The
verdicts themselves are pure functions of (error type, current state,
attribution), so they are decided here, tested without a single double, and
MUTATED at the end of the cycle (task 4.5) against the code that ships. A guard
whose falsifiability depends on five fakes being wired right is a guard nobody
can prove.

It is also the rollback boundary the tasks name for cluster E: delete this
module and the engine loses suspension, it does not break.

THE THIRD VERDICT IS THE ONE THAT SAVES DATA
---------------------------------------------
``UNDETERMINED`` exists because 5xx, a timeout or a quota answer is not a
negative answer. Without it, a transient Drive outage turns into a deletion:
every branch would have to fall into "gone" or "access lost", and "gone" is the
one that cuts content. It enables NO action over the content and defers the
decision to the next run — which is only true because the caller also holds the
cursor back, so the same change is seen again.
"""

from __future__ import annotations

from dataclasses import dataclass

from mobeats_kb.ports.drive_port import (
    DriveAccessDenied,
    DriveError,
    DriveNotFound,
)

#: States a tracked file can be in when it is still worth deciding something
#: about. ``tombstoned`` is deliberately absent: a human deleted that source and
#: the feed MUST NOT resurrect it (design §D9, rule 3).
LIVE_STATES: tuple[str, ...] = ("pending", "ingested", "suspended", "removed", "access_lost")

#: The states whose chunks are ALREADY out of retrieval, because reaching them
#: ran ``soft_delete_active_chunks`` + ``delete_by_term``.
CUT_STATES: tuple[str, ...] = ("removed", "suspended")

#: "It is gone from Drive". Named because two different signals reach it — a 404
#: and a file found in the bin — and both must write the SAME state.
REMOVED_STATE = "removed"


@dataclass(frozen=True, slots=True)
class RemovedVerdict:
    """What a ``removed=True`` signal turned out to mean, once disambiguated.

    Attributes:
        name: the verdict, for logs.
        next_state: the ``drive_file_state.state`` to write, or None when the
            answer authorises writing nothing at all.
        cuts_content: whether the chunks leave retrieval. TRUE for exactly ONE
            verdict, and that asymmetry is the whole point of the type.
        defers_the_run: whether the run must NOT advance its cursor, so the same
            change is seen again. "The decision is postponed to the next run" is
            only true if the next run still gets to see the signal.
    """

    name: str
    next_state: str | None
    cuts_content: bool
    defers_the_run: bool


#: 404 — the file really is gone. The ONLY verdict that authorises the cut, and
#: even then the raw copy in S3 stays (R2/D8): purging it is a human action.
GONE = RemovedVerdict(
    name="gone", next_state=REMOVED_STATE, cuts_content=True, defers_the_run=False
)

#: 403 — we lost READ ACCESS; the content did not disappear. Deleting anything
#: here destroys a corpus over a permission change (R1). The state is recorded
#: —the spec requires the file to report "acceso perdido"— and NOTHING else is
#: written: no chunk, no index document, no S3 object, no `sources` row.
ACCESS_LOST = RemovedVerdict(
    name="access_lost", next_state="access_lost", cuts_content=False, defers_the_run=False
)

#: 5xx, timeout, quota, a credential we could not build, or any Drive error this
#: module does not know: NOT a verdict. Writes no state and touches no content.
UNDETERMINED = RemovedVerdict(
    name="undetermined", next_state=None, cuts_content=False, defers_the_run=True
)


def classify_removed_signal(error: DriveError) -> RemovedVerdict:
    """Turn the failure of ``files.get`` into the three-way verdict of D10.

    The distinction lives in the exception TYPE, never in a flag or in
    ``str(exc)``, so a caller cannot confuse a 403 with a 404 by being careless.

    The default is ``UNDETERMINED`` and not an exception: a Drive error nobody
    classified yet MUST NOT be able to authorise cutting content. The expensive
    mistake here is one-directional.

    Args:
        error: the exception ``DrivePort.get_file`` raised.

    Returns:
        The verdict. ``GONE`` is the only one whose ``cuts_content`` is True.
    """
    if isinstance(error, DriveNotFound):
        return GONE
    if isinstance(error, DriveAccessDenied):
        return ACCESS_LOST
    return UNDETERMINED


def should_suspend(
    *,
    current_state: str,
    source_id: str | None,
    owning_collection: str,
    resolved_collection: str | None,
) -> bool:
    """Whether a tracked file whose attribution was just re-resolved must suspend.

    ANY change of the attributed collection suspends — not only a change of
    sensitivity. Two Areas with the same sensitivity are two audiences, and
    comparing ``sensitivity`` values would be a looser guard that is easier to
    break (design D9, rule 1).

    ``resolved_collection is None`` — the file left every linked folder — is a
    change like any other, and the one that matters most: the rule "a file
    outside every linked folder is ignored" holds ONLY for files that were never
    tracked. Ignoring it here would leave a document answering queries
    indefinitely after somebody pulled it out of the governed corpus.

    Args:
        current_state: the state the row is in right now.
        source_id: the source whose chunks are exposed, or None when this file
            never reached ingestion.
        owning_collection: the collection the row is attributed to today.
        resolved_collection: what the ancestor walk just resolved, or None.

    Returns:
        True when the chunks must leave retrieval and the row must wait for a
        human. False when there is nothing exposed to cut (``source_id is
        None``), when the row is already suspended (the LIFT owns that case), or
        when the file is tombstoned (a human deleted it).
    """
    if current_state == "suspended" or current_state not in LIVE_STATES:
        return False
    if resolved_collection is None:
        # It left the governed corpus. Even with nothing ingested yet, the row
        # MUST stop being dispatchable: materializing it would create a source in
        # a collection that no longer contains the file.
        return True
    if source_id is None:
        # Moved between two linked folders before anything was ever ingested. No
        # audience ever saw it, so re-pointing the intention at the new folder is
        # the whole correction; suspending would park the file waiting for a
        # human decision nobody has to make.
        return False
    return resolved_collection != owning_collection


def should_lift(*, suspended_from: str | None, resolved_collection: str | None) -> bool:
    """Whether a suspended file goes back into the corpus (D26).

    The exit from a suspension is moving the file back to its original folder in
    Drive: the run that sees it there finds the attributed collection equal to
    the one the chunks belong to, and lifts by itself.

    THE CALLER MUST HAVE RESOLVED ``resolved_collection`` AGAINST THE API, NEVER
    AGAINST THE CACHED FOLDER MAP. This function cannot enforce that — it only
    compares two ids — and that is exactly why the requirement is written at the
    call site too: a stale ``drive_folder_map`` is the ONE way the automatic lift
    can over-expose a document, by making the attribution "match" an answer that
    is no longer true.

    Args:
        suspended_from: the collection the chunks were ingested under.
        resolved_collection: the freshly resolved attribution, or None when the
            file is outside every linked folder.

    Returns:
        True only when the file is back where its content already belongs.
    """
    if resolved_collection is None or suspended_from is None:
        return False
    return resolved_collection == suspended_from


def hash_to_carry(*, previous_state: str, content_hash: str | None) -> str | None:
    """The hash a row keeps when it goes back to ``pending``.

    THE DEDUPE BY HASH (D7) ASSUMES SOMETHING THAT STOPS BEING TRUE AFTER A CUT.
    "The exported content hash did not change" is used to conclude "the chunks
    already reflect these bytes, so re-ingesting is waste". Once a suspension or
    a 404 archived those chunks and purged the index, the premise is false: the
    bytes are the same AND there are no chunks. Carrying the hash forward would
    make the dispatcher take the no-op branch, mark the row ``ingested`` and
    leave the document permanently out of retrieval — with every state saying it
    is fine.

    Dropping the hash costs one re-export and one re-embedding of a document a
    human explicitly brought back. That is the cheap side of the trade.

    Args:
        previous_state: the state the row is leaving.
        content_hash: the hash recorded by the last ingestion.

    Returns:
        None when the previous state had its chunks cut, the hash otherwise.
    """
    if previous_state in CUT_STATES:
        return None
    return content_hash
