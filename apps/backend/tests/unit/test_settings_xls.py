"""XLS ingestion settings (ingesta-xls, spec xls-settings)."""

from __future__ import annotations

from mobeats_kb.api.settings import Settings


def test_xls_projection_caps_default_to_the_xlsx_values() -> None:
    settings = Settings()

    assert settings.xls_max_upload_bytes == settings.xlsx_max_upload_bytes
    assert settings.xls_max_rows == settings.xlsx_max_rows
    assert settings.xls_max_cells == settings.xlsx_max_cells
    assert settings.xls_max_output_bytes == settings.xlsx_max_output_bytes
    assert settings.xls_max_sheets == 1024


def test_xls_caps_are_their_own_fields_not_aliases_of_the_xlsx_ones(monkeypatch) -> None:
    """The spec requires own fields so the formats can diverge later: moving
    an XLS cap must not move its XLSX counterpart, nor the reverse."""
    monkeypatch.setenv("XLS_MAX_ROWS", "7")
    monkeypatch.setenv("XLSX_MAX_CELLS", "9")

    settings = Settings()

    assert settings.xls_max_rows == 7
    assert settings.xlsx_max_rows == 220_000
    assert settings.xlsx_max_cells == 9
    assert settings.xls_max_cells == 8_000_000
