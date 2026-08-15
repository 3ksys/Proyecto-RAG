"""Tests for `_process_memory_mib`, the worker's memory probe.

WHY THIS FILE EXISTS
--------------------
This probe is instrumentation, and instrumentation that lies is worse than no
instrumentation: the numbers it emits are what the worker's pod memory limit
gets re-derived from (charts/mobeats-kb/values.yaml). A silent unit error —
reporting kB as MiB, or reading VmSize instead of VmRSS — would produce a
plausible figure nobody could tell apart from the truth until the next OOMKill.

So these tests pin the PARSING against a byte-exact `/proc/self/status`
fixture, not against "it returned some number".

Context: on 2026-08-15 a 5.6 MiB JSON (legitimately under the 6 MiB cap)
OOMKilled the worker in dev. The pod limit was the generic 256Mi/512Mi block
copied from `api`, never derived from anything, and nothing measured the
process baseline. This probe is what closes that gap.
"""

from __future__ import annotations

from pathlib import Path

from mobeats_kb.infrastructure.adapters.queue.worker_settings import _process_memory_mib

# A real /proc/self/status is ~55 lines. This keeps the surrounding fields that
# matter for the parser: VmHWM sits BEFORE VmRSS (so a parser that assumed order
# would break), and VmPeak/VmSize are near-identical prefixes that a sloppy
# `startswith` would match by mistake.
_PROC_STATUS_SAMPLE = """\
Name:\tpython3
Umask:\t0022
State:\tS (sleeping)
Tgid:\t1
Pid:\t1
VmPeak:\t 1263488 kB
VmSize:\t 1198372 kB
VmLck:\t       0 kB
VmPin:\t       0 kB
VmHWM:\t  524288 kB
VmRSS:\t  262144 kB
RssAnon:\t  240000 kB
Threads:\t9
"""


def _write_status(tmp_path: Path, content: str) -> str:
    target = tmp_path / "status"
    target.write_text(content, encoding="ascii")
    return str(target)


def test_parses_rss_and_peak_converting_kb_to_mib(tmp_path: Path) -> None:
    """The two figures must come back in MiB, from VmRSS and VmHWM specifically.

    262144 kB = 256.0 MiB and 524288 kB = 512.0 MiB — chosen so a kB/MiB mixup
    or a 1000-vs-1024 divisor lands on an obviously wrong number instead of a
    near-miss.
    """
    result = _process_memory_mib(_write_status(tmp_path, _PROC_STATUS_SAMPLE))

    assert result is not None, "a well-formed /proc/self/status must parse"
    rss, peak = result
    assert rss == 256.0, f"VmRSS 262144 kB must read as 256.0 MiB, got {rss}"
    assert peak == 512.0, f"VmHWM 524288 kB must read as 512.0 MiB, got {peak}"


def test_does_not_confuse_vmpeak_or_vmsize_with_the_fields_it_wants(tmp_path: Path) -> None:
    """VmPeak/VmSize are VIRTUAL memory and are ~5x larger than the resident set.

    Reading either one would inflate the reported figure enough to make an
    OOMKill look impossible right up until it happens. The sample deliberately
    puts both before the real fields.
    """
    rss, peak = _process_memory_mib(_write_status(tmp_path, _PROC_STATUS_SAMPLE))  # type: ignore[misc]

    assert rss != 1198372 / 1024, "read VmSize instead of VmRSS"
    assert peak != 1263488 / 1024, "read VmPeak instead of VmHWM"


def test_returns_none_where_proc_does_not_exist(tmp_path: Path) -> None:
    """macOS/Windows in development have no /proc — the worker must still boot.

    The probe is diagnostics; it may never be the reason a worker fails to
    start.
    """
    assert _process_memory_mib(str(tmp_path / "definitely-not-here")) is None


def test_returns_none_when_the_expected_fields_are_absent(tmp_path: Path) -> None:
    """A /proc that parses but lacks VmRSS/VmHWM must yield None, not a partial.

    Returning half the answer would log a peak of 0.0 MiB and read as "plenty
    of headroom" — the exact opposite of the truth.
    """
    assert _process_memory_mib(_write_status(tmp_path, "Name:\tpython3\nThreads:\t9\n")) is None


def test_returns_none_on_a_malformed_value_instead_of_raising(tmp_path: Path) -> None:
    """A garbled field must not take the worker down on startup."""
    broken = _PROC_STATUS_SAMPLE.replace("VmRSS:\t  262144 kB", "VmRSS:\tnot-a-number kB")

    assert _process_memory_mib(_write_status(tmp_path, broken)) is None
