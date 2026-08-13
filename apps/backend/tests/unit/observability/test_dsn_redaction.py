"""RED-first: a DSN must never reach the logs with its password intact.

Observed in AWS dev on 2026-08-13, the first worker boot AFTER I-LOG-1 made
`INFO` records actually emit:

    INFO mobeats_kb.worker arq worker startup —
    redis_url=rediss://:<REAL PASSWORD>@master.mobeats-kb-dev-valkey...

The leaking line (`worker_settings.py:436`) predates this change — but it was
INERT while every `mobeats_kb.*` INFO record was discarded. Making logging work
turned a dormant line into a live credential leak on every worker start, so it
is this change's consequence to fix.

`redact_dsn` keeps what makes the log useful (scheme, host, port, path) and
drops only the credentials.
"""

import pytest

from mobeats_kb.api.logging_config import redact_dsn

# The exact shape observed in the dev log, with the password replaced.
_VALKEY = (
    "rediss://:s3cr3tpassw0rd@master.mobeats-kb-dev-valkey.s435yv.use1.cache.amazonaws.com:6379/0"
)
_PG = "postgresql+asyncpg://mobeats_app:mobeats_app_local@mobeats-kb-postgres-rw:5432/mobeats_kb"


@pytest.mark.parametrize(
    ("dsn", "secret"),
    [
        (_VALKEY, "s3cr3tpassw0rd"),
        (_PG, "mobeats_app_local"),
    ],
)
def test_redact_dsn_removes_the_password(dsn: str, secret: str) -> None:
    """The secret MUST NOT survive redaction, in any form."""
    out = redact_dsn(dsn)
    assert secret not in out, f"password survived redaction: {out}"


def test_redact_dsn_keeps_what_makes_the_log_useful() -> None:
    """Host, port and database MUST survive — otherwise the log says nothing.

    A redaction that returns a constant is trivially 'safe' and useless. This is
    the half that stops the fix from degrading into that.
    """
    out = redact_dsn(_VALKEY)
    assert "master.mobeats-kb-dev-valkey.s435yv.use1.cache.amazonaws.com" in out
    assert "6379" in out
    assert out.startswith("rediss://")


def test_redact_dsn_keeps_the_username_but_not_the_password() -> None:
    """The username is diagnostic (which role connected); the password is not."""
    out = redact_dsn(_PG)
    assert "mobeats_app" in out
    assert "mobeats_app_local" not in out


def test_redact_dsn_passes_through_a_dsn_with_no_credentials() -> None:
    """No credentials, nothing to hide — must not mangle the value."""
    plain = "redis://mobeats-kb-valkey:6379/0"
    assert redact_dsn(plain) == plain


def test_redact_dsn_handles_none_and_empty_without_raising() -> None:
    """Called at startup: it must never be the reason a worker fails to boot."""
    assert redact_dsn("") == ""
    assert redact_dsn(None) is None


def test_no_logger_call_passes_a_dsn_setting_unredacted() -> None:
    """The WIRING guard — and a note on why it reads source instead of stdout.

    A FIRST ATTEMPT AT THIS TEST drove `_worker_startup` and asserted the secret
    was absent from captured stdout. It PASSED with the raw DSN restored — proven
    by mutation. Diagnosis: `_worker_startup` raises on the mocked settings
    BEFORE reaching the log line, so the assertion held over output where the
    line had never executed. Vacuous by construction — the exact defect class
    this project keeps paying for, written while fixing an instance of it.

    So this asserts the PROPERTY (no logger call passes a bare DSN) instead of
    its OBSERVABILITY (what reached stdout). Reading source is crude, but it
    discriminates: the mutation that defeated the runtime version fails here.

    Repo-wide on purpose. The observed leak was one line, but the CLASS is "log a
    DSN setting" — fixing only the site that was seen leaves the next one free to
    reappear, and this one was found in a production log, not in a test.
    """
    import re
    from pathlib import Path

    import mobeats_kb

    root = Path(mobeats_kb.__file__).parent
    pattern = re.compile(
        r"logger\.\w+\([^)]*settings\.\w*(?:url|dsn)\w*",
        re.IGNORECASE | re.DOTALL,
    )
    offenders: list[str] = []
    for py in sorted(root.rglob("*.py")):
        for match in pattern.finditer(py.read_text(encoding="utf-8")):
            snippet = " ".join(match.group(0).split())
            if "redact_dsn" not in snippet:
                offenders.append(f"{py.relative_to(root)}: {snippet[:100]}")

    assert not offenders, (
        "logger call(s) pass a DSN setting without redact_dsn — a DSN carries a "
        "password:\n" + "\n".join(offenders)
    )
