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
GONE = RemovedVerdict(name="gone", next_state="removed", cuts_content=True, defers_the_run=False)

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
