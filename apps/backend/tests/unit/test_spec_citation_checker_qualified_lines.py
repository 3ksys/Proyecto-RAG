"""El gate de citas ve las lineas de verificacion CALIFICADAS.

POR QUE EXISTE
--------------
`CITATION_RE` exigia `:_` inmediatamente despues de la herramienta, asi que una
linea como `_Verificacion pytest (integracion, testcontainers):_ `test_x`` no
matcheaba: la cita no fallaba, DESAPARECIA del corpus. Medido el 2026-10-21:
161 citas en 17 specs que el gate imprimia como OK sin haberlas mirado.

Es un falso negativo, la clase peor de este checker: se ve exactamente igual
que "ninguna cita nueva sin resolver".

Los tests arman specs sinteticos en `tmp_path` y apuntan `SPECS` ahi, salvo el
ultimo, que afirma sobre el arbol real para que el contrato no quede verde
solo en el laboratorio.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_CHECKER = _REPO_ROOT / "scripts" / "check-spec-citations.py"


@pytest.fixture(scope="module")
def checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_citation_checker_qualified", _CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _collect(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *lines: str
) -> list[tuple[str, str]]:
    """Escribe un spec con `lines` y devuelve `(herramienta, nombre)` por cita."""
    spec_dir = tmp_path / "specs" / "cap"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setattr(checker, "SPECS", tmp_path / "specs")
    return [(tool, name) for _spec, _ln, tool, name in checker.collect_citations()]


def test_qualified_verification_lines_are_extracted(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = _collect(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest (unit):_ `test_alpha`",
        "- _Verificación pytest (integración, testcontainers):_ `test_beta` — nota",
        "- _Verificación vitest (existente, sin renombrar):_ `test_gamma`",
        "- _Verificación Playwright (misma medición):_ `test_delta`",
        "- _Verificacion pytest (mutación obligatoria):_ `test_epsilon`",
    )

    assert got == [
        ("pytest", "test_alpha"),
        ("pytest", "test_beta"),
        ("vitest", "test_gamma"),
        ("playwright", "test_delta"),
        ("pytest", "test_epsilon"),
    ]


def test_a_qualified_line_extracts_the_same_citation_as_its_unqualified_form(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El calificador no cambia QUE se extrae: mismo tool, mismo primer nombre.

    El cuerpo lleva un segundo backtick y un parentesis propio para fijar que
    el grupo del cuerpo sigue siendo el mismo (solo el primer nombre cuenta).
    """
    body = "`test_same_name` (`apps/backend/tests/x.py`) — (Previously: `test_old`)"
    got = _collect(
        checker,
        tmp_path,
        monkeypatch,
        f"- _Verificación pytest:_ {body}",
        f"- _Verificación pytest (unit, función pura):_ {body}",
    )

    assert got == [("pytest", "test_same_name"), ("pytest", "test_same_name")]


def test_a_parenthetical_that_is_not_the_qualifier_is_not_mis_extracted(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El ensanche admite EXACTAMENTE un parentesis entre la herramienta y `:_`.

    Ni un `_Verificacion:_` sin herramienta con un parentesis en el cuerpo, ni
    texto suelto sin parentesis de apertura entre la herramienta y `:_`, ni un
    parentesis antes de la herramienta, son una cita tipada.
    """
    got = _collect(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación:_ (pytest) `test_untyped`",
        "- _Verificación pytest sin calificar):_ `test_no_open_paren`",
        "- _Verificación (unit) pytest:_ `test_qualifier_before_tool`",
        "- Ver la nota (pytest):_ `test_not_a_marker`",
        "- _Verificación pytest (unit):_ `test_real` (ver también `test_other`)",
    )

    assert got == [("pytest", "test_real")]


def test_the_real_tree_has_qualified_citations_in_the_corpus(checker: ModuleType) -> None:
    """Sobre los specs REALES: una cita calificada conocida entra al corpus.

    `rag-evaluation` cita su test de reporte con `_Verificacion pytest (unit):_`.
    Con el regex viejo esa cita no existia para el gate.
    """
    cited = {(spec.parent.name, name) for spec, _ln, _tool, name in checker.collect_citations()}

    assert (
        "rag-evaluation",
        "test_report_contains_config_models_dataset_hash_and_per_turn_metrics",
    ) in cited
