"""``identity_database_url`` — an empty value is a STARTUP ERROR, not a default.

design.md §8 R3 promised two things and this file covers the first: unlike
``reconciler_database_url`` (empty on purpose — that role is created ``NOLOGIN``
and an unwired environment is the expected state), the ``mobeats_identity`` role
is on the hot path of EVERY protected request from the moment its migration
lands. An unset ``IDENTITY_DATABASE_URL`` must stop the process, not silently
fall back to a URL with a dev password baked into the source.

The field used to carry a non-empty hardcoded default, which made the empty case
unreachable — the comment above it claimed a behaviour the next four lines
forbade.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError


def test_identity_database_url_default_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """No hardcoded fallback DSN. The default is empty, and empty is rejected.

    Asserting on the class default rather than on a constructed instance: the
    point is that no credential is embedded in the source at all.
    """
    from mobeats_kb.api.settings import Settings

    field = Settings.model_fields["identity_database_url"]
    assert field.default == "", (
        "identity_database_url must NOT ship a hardcoded DSN — a non-empty default "
        "makes the 'empty is a startup error' promise of design R3 unreachable and "
        "puts a dev password in the source"
    )


def test_empty_identity_database_url_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicitly empty env var fails validation, loudly."""
    monkeypatch.setenv("IDENTITY_DATABASE_URL", "")

    from mobeats_kb.api import settings as settings_module
    from mobeats_kb.api.settings import Settings

    settings_module.get_settings.cache_clear()
    try:
        with pytest.raises(ValidationError, match="IDENTITY_DATABASE_URL"):
            Settings()
    finally:
        settings_module.get_settings.cache_clear()


def test_blank_identity_database_url_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whitespace is empty too — otherwise a stray space in a Secret passes the gate."""
    monkeypatch.setenv("IDENTITY_DATABASE_URL", "   ")

    from mobeats_kb.api import settings as settings_module
    from mobeats_kb.api.settings import Settings

    settings_module.get_settings.cache_clear()
    try:
        with pytest.raises(ValidationError, match="IDENTITY_DATABASE_URL"):
            Settings()
    finally:
        settings_module.get_settings.cache_clear()


def test_populated_identity_database_url_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    """The positive control — this is what proves the two tests above are not passing
    for some unrelated validation error."""
    monkeypatch.setenv(
        "IDENTITY_DATABASE_URL",
        "postgresql+asyncpg://mobeats_identity:pw@localhost:5432/mobeats_kb",
    )

    from mobeats_kb.api import settings as settings_module
    from mobeats_kb.api.settings import Settings

    settings_module.get_settings.cache_clear()
    try:
        assert Settings().identity_database_url == (
            "postgresql+asyncpg://mobeats_identity:pw@localhost:5432/mobeats_kb"
        )
    finally:
        settings_module.get_settings.cache_clear()


def test_reconciler_database_url_stays_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    """The asymmetry the comment claims must actually hold in both directions.

    Without this, tightening ``identity_database_url`` could be copy-pasted onto
    ``reconciler_database_url`` and turn an intentionally inert sweeper into a
    startup failure for every environment that never wired it.
    """
    monkeypatch.delenv("RECONCILER_DATABASE_URL", raising=False)

    from mobeats_kb.api import settings as settings_module
    from mobeats_kb.api.settings import Settings

    settings_module.get_settings.cache_clear()
    try:
        assert Settings().reconciler_database_url == ""
    finally:
        settings_module.get_settings.cache_clear()
