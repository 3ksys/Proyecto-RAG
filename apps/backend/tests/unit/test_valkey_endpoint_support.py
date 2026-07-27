"""Unit tests for the Valkey test-endpoint helpers.

Second service migrated to dual-mode (container locally, external service in CI)
after Postgres — see tests/support/postgres_endpoint.py for the why.

ISOLATION IS DIFFERENT FROM POSTGRES, AND RISKIER
-------------------------------------------------
Postgres gets a throwaway DATABASE per fixture. Redis/Valkey has no cheap
equivalent: the natural reset is ``FLUSHDB``, which is DESTRUCTIVE. If someone
points ``KB_TEST_VALKEY_HOST`` at a real instance, a blind flush destroys data.

So the helper is FAIL-CLOSED: it refuses to touch a database that already has
keys unless the operator explicitly opts in. A fresh CI service is empty, so the
happy path is unaffected; a mispointed variable stops loudly instead of wiping.
The default database index is also the last one (15) rather than 0, where real
data almost always lives.
"""

from __future__ import annotations

import pytest

from tests.support.env_flags import is_truthy
from tests.support.valkey_endpoint import (
    build_valkey_url,
    external_valkey_config,
    flush_refusal,
)

# =============================================================================
# is_truthy — shared env-flag parsing
# =============================================================================


def test_truthy_values() -> None:
    """Accepts the usual affirmatives, case- and whitespace-insensitive."""
    for value in ("1", "true", "TRUE", "True", "yes", "on", "  1  "):
        assert is_truthy(value) is True, value


def test_falsy_values() -> None:
    """Absent, blank, and explicit negatives are all False."""
    for value in (None, "", "   ", "0", "false", "FALSE", "no", "off", "banana"):
        assert is_truthy(value) is False, value


# =============================================================================
# external_valkey_config — activation + defaults
# =============================================================================


def test_external_mode_is_off_without_host() -> None:
    """No host → None → keep using testcontainers (local default)."""
    assert external_valkey_config({}) is None


def test_external_mode_is_off_when_host_is_blank() -> None:
    """A blank host must not half-activate external mode."""
    assert external_valkey_config({"KB_TEST_VALKEY_HOST": "  "}) is None


def test_external_mode_defaults_to_the_last_database_not_zero() -> None:
    """Default db is 15, NOT 0.

    If the variable is ever mispointed at a real instance, db 0 is where real
    data lives. Defaulting to the last index limits the blast radius; the
    non-empty guard is the actual protection.
    """
    config = external_valkey_config({"KB_TEST_VALKEY_HOST": "localhost"})
    assert config is not None
    assert config.host == "localhost"
    assert config.port == 6379
    assert config.db == 15
    assert config.allow_flush is False


def test_external_mode_reads_all_knobs() -> None:
    """Port, db and the flush override are all configurable."""
    config = external_valkey_config(
        {
            "KB_TEST_VALKEY_HOST": "valkey.internal",
            "KB_TEST_VALKEY_PORT": "16379",
            "KB_TEST_VALKEY_DB": "3",
            "KB_TEST_VALKEY_ALLOW_FLUSH": "1",
        }
    )
    assert config is not None
    assert (config.host, config.port, config.db) == ("valkey.internal", 16379, 3)
    assert config.allow_flush is True


def test_non_numeric_port_fails_loudly() -> None:
    """A typo must NOT silently fall back and connect somewhere else."""
    with pytest.raises(ValueError, match="KB_TEST_VALKEY_PORT"):
        external_valkey_config({"KB_TEST_VALKEY_HOST": "h", "KB_TEST_VALKEY_PORT": "nope"})


def test_out_of_range_port_fails_loudly() -> None:
    with pytest.raises(ValueError, match="KB_TEST_VALKEY_PORT"):
        external_valkey_config({"KB_TEST_VALKEY_HOST": "h", "KB_TEST_VALKEY_PORT": "70000"})


def test_non_numeric_db_fails_loudly() -> None:
    with pytest.raises(ValueError, match="KB_TEST_VALKEY_DB"):
        external_valkey_config({"KB_TEST_VALKEY_HOST": "h", "KB_TEST_VALKEY_DB": "x"})


def test_negative_db_fails_loudly() -> None:
    """Redis database indexes are non-negative."""
    with pytest.raises(ValueError, match="KB_TEST_VALKEY_DB"):
        external_valkey_config({"KB_TEST_VALKEY_HOST": "h", "KB_TEST_VALKEY_DB": "-1"})


# =============================================================================
# build_valkey_url — the value the fixtures yield
# =============================================================================


def test_url_shape_matches_what_the_fixtures_built_by_hand() -> None:
    """The existing fixtures yielded redis://host:port/db — keep it byte-identical."""
    assert build_valkey_url("127.0.0.1", 6379, 0) == "redis://127.0.0.1:6379/0"


def test_url_includes_the_selected_database() -> None:
    """External mode uses a non-zero db; the URL must carry it or clients hit db 0."""
    assert build_valkey_url("valkey", 6379, 15) == "redis://valkey:6379/15"


# =============================================================================
# flush_refusal — the fail-closed guard
# =============================================================================


def test_empty_database_is_safe_to_use() -> None:
    """A fresh CI service is empty → proceed silently."""
    assert flush_refusal(db_size=0, allow_flush=False, db=15) is None


def test_non_empty_database_is_refused_by_default() -> None:
    """This is the guard: never wipe data nobody asked us to wipe."""
    refusal = flush_refusal(db_size=42, allow_flush=False, db=15)
    assert refusal is not None
    assert "42" in refusal
    assert "15" in refusal
    assert "KB_TEST_VALKEY_ALLOW_FLUSH" in refusal


def test_non_empty_database_is_allowed_with_the_explicit_override() -> None:
    """The operator can opt in — e.g. cleaning up after a crashed run."""
    assert flush_refusal(db_size=42, allow_flush=True, db=15) is None


def test_empty_database_with_override_is_also_fine() -> None:
    """The override must not invert the check."""
    assert flush_refusal(db_size=0, allow_flush=True, db=15) is None
