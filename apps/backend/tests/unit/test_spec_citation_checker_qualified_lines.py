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


# ---------------------------------------------------------------------------
# Citas MULTILINEA (cambio `gate-de-citas-multilinea`, 2026-10-21).
#
# El colector leia linea por linea: con el marcador solo en su linea y los
# nombres en la siguiente, el cuerpo quedaba vacio y la cita desaparecia; con el
# calificador partido en dos lineas, el marcador ni siquiera matcheaba. Mismo
# falso negativo que el calificador: se ve igual que "OK".
# ---------------------------------------------------------------------------


def _collect_at(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *lines: str
) -> list[tuple[int, str, str]]:
    """Como `_collect`, pero con el numero de linea de cada cita."""
    spec_dir = tmp_path / "specs" / "cap"
    spec_dir.mkdir(parents=True)
    (spec_dir / "spec.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    monkeypatch.setattr(checker, "SPECS", tmp_path / "specs")
    return [(ln, tool, name) for _spec, ln, tool, name in checker.collect_citations()]


def test_names_on_the_line_after_the_marker_are_extracted_at_the_marker_line(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La cita se reporta en la linea del MARCADOR, no en la del nombre."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- **THEN** algo pasa",
        "- _Verificación pytest (integración):_",
        "  `test_on_the_next_line`",
        "  (`test_file.py`)",
        "- _Verificación vitest:_",
        "  `test_unqualified_next_line` — nota",
    )

    assert got == [
        (2, "pytest", "test_on_the_next_line"),
        (5, "vitest", "test_unqualified_next_line"),
    ]


def test_the_continuation_spans_several_lines_until_a_name_appears(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_ **PARCIAL.** El test",
        "  que cubre esto es",
        "  `test_third_line` y no `test_second_name`",
    )

    assert got == [(1, "pytest", "test_third_line")]


@pytest.mark.parametrize(
    "stop",
    [
        "",
        "- `test_in_a_new_bullet`",
        "* `test_in_a_star_bullet`",
        "1. `test_in_a_numbered_item`",
        "## `test_in_a_heading`",
        "**THEN** `test_in_a_then_line`",
        "**AND** `test_in_an_and_line`",
        "```",
    ],
    ids=["blank", "bullet", "star-bullet", "numbered", "heading", "then", "and", "fence"],
)
def test_each_stop_condition_ends_the_continuation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop: str
) -> None:
    """Ni la linea de corte ni la prosa que la sigue se extraen."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_",
        stop,
        "  `test_after_the_stop`",
    )

    assert got == []


def test_another_marker_ends_the_continuation_and_keeps_its_own_citation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El nombre bajo el segundo marcador es del segundo, no del primero.

    El segundo marcador NO va en un bullet a proposito: asi el unico corte que
    puede frenar al primero es el propio marcador.
    """
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_",
        "  _Verificación vitest:_",
        "  `test_owned_by_the_second_marker`",
    )

    assert got == [(2, "vitest", "test_owned_by_the_second_marker")]


def test_the_continuation_is_bounded(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un nombre a `MAX_CONTINUATION_LINES` lineas entra; uno mas abajo, no."""
    bound = checker.MAX_CONTINUATION_LINES
    prose = ["  prosa sin nombres"] * (bound - 1)
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_",
        *prose,
        "  `test_inside_the_bound`",
        "",
        "- _Verificación vitest:_",
        *prose,
        "  prosa sin nombres",
        "  `test_beyond_the_bound`",
    )

    assert got == [(1, "pytest", "test_inside_the_bound")]


def test_a_qualifier_split_across_two_lines_is_extracted(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El `(` queda abierto en una linea y el `):_` cae en la siguiente."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest (integración, `mobeats_app` + RLS real — requiere Docker y",
        "  `KB_REQUIRE_INTEGRATION=1`):_ `test_split_same_line_body`",
        "",
        "- _Verificación pytest (integración; mata al mutante",
        "  que quita el `DELETE` hijo):_",
        "  `test_split_body_on_the_next_line`",
    )

    assert got == [
        (1, "pytest", "test_split_same_line_body"),
        (4, "pytest", "test_split_body_on_the_next_line"),
    ]


def test_a_split_qualifier_is_bounded(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un `(` que nunca se cierra no se come el resto del archivo."""
    bound = checker.MAX_CONTINUATION_LINES
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest (abierto",
        *(["  sigue el calificador"] * bound),
        "  cierra):_ `test_beyond_the_bound`",
    )

    assert got == []


def test_a_same_line_citation_is_unchanged(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si el cuerpo ya tiene nombres, la linea siguiente no se mira.

    Incluye un cuerpo cuyo primer nombre NO es `test_...`: hoy no produce cita,
    y la continuacion no debe 'rescatarlo' con un nombre de la linea de abajo.
    """
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_ `test_same_line` y prosa",
        "  `test_not_this_one`",
        "- _Verificación vitest:_ `QueryRequest` en `types/api.test.ts`",
        "  `test_not_rescued`",
    )

    assert got == [(1, "pytest", "test_same_line")]


def test_a_marker_quoted_in_inline_code_takes_no_continuation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`` `_Verificacion pytest:_` `` entre backticks es una MENCION del marcador
    (prosa que cuenta lineas de verificacion), no una cita: la linea de abajo
    no es su cuerpo. Caso real: `ingestion-pipeline`, nota de recuento."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "> Recuento: la base tiene **8** líneas `_Verificación pytest:_`; el delta **0**.",
        "> Las que no se trasladaron (`test_mentioned_in_prose`,",
    )

    assert got == []


def test_a_historical_citaba_mention_is_not_taken_as_the_continuation_citation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`citaba` cuenta la HISTORIA de la cita (el test retirado o inexistente),
    no la cita. Es la misma convencion que `(Previously: citaba ...)`. Casos
    reales: `auto-instrumentation` (**SIN VERIFICAR.** Lo citaba ...) y
    `semantic-retrieval` (el gate es un comando; 'citaba `test_...`, un nombre
    que no existe').

    Control positivo al final: sin `citaba`, la misma forma SI se extrae.
    """
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_ **SIN VERIFICAR.** Lo citaba",
        "  `test_retired_on_the_next_line`, que no prueba nada.",
        "",
        "- _Verificación pytest:_ el gate `uv run lint-imports`,",
        "  que es la aceptación que el escenario declara.",
        "  (Corregido: citaba `test_that_never_existed`, un nombre que no existe.)",
        "",
        "- _Verificación pytest:_ comparte propiedad con",
        "  `test_shared_property`",
        "",
        "- _Verificación pytest (integración):_",
        "  `test_live_name` — reescribe al anterior (Previously: citaba `test_old_name`)",
    )

    # La ultima: `citaba` corta DONDE aparece, no la linea entera; el nombre
    # vivo que va antes sigue siendo la cita.
    assert got == [(8, "pytest", "test_shared_property"), (11, "pytest", "test_live_name")]


def test_the_real_tree_has_multiline_citations_in_the_corpus(checker: ModuleType) -> None:
    """Sobre los specs REALES: una cita con el nombre en la linea siguiente y otra
    con el calificador partido entran al corpus, en la linea del marcador."""
    cited = {(spec.parent.name, name): ln for spec, ln, _tool, name in checker.collect_citations()}

    next_line = (
        "api-endpoints",
        "test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it",
    )
    split = (
        "api-endpoints",
        "test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key",
    )
    assert next_line in cited
    assert split in cited


def test_a_quoted_marker_produces_no_citation_even_with_a_name_on_its_own_line(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un marcador entre backticks es una MENCION: no produce cita ni por
    continuacion ni con un nombre en su PROPIA linea. Caso real (RELIABILITY-001):
    el GIVEN de un scenario del delta de `ci-cd-scaffold` mencionaba el marcador
    y un nombre de ejemplo en la misma linea, y archivarlo fabricaba una cita
    colgada que hacia fallar el gate."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- **GIVEN** `` `_Verificación pytest (integración):_` `` solo en la línea 2 y "
        "`` `test_named_in_prose` `` en la 3",
        "> La base tiene líneas `_Verificación vitest:_` como `test_also_in_prose`.",
    )

    assert got == []


def test_a_real_marker_after_a_quoted_one_on_the_same_line_is_extracted(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si el marcador de mas a la izquierda esta entre backticks, se sigue buscando
    un marcador REAL mas adelante en la misma linea: la mencion no se lleva la
    linea entera. Y la cita es de ESE marcador -- su herramienta, su cuerpo y su
    continuacion --, no de la mencion."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "> Las líneas `_Verificación vitest:_` se escriben así: "
        "_Verificación pytest:_ `test_real_after_quoted`",
        "",
        "> Igual que las `_Verificación pytest:_` de arriba: _Verificación vitest:_",
        "  `test_real_on_the_next_line`",
    )

    assert got == [
        (1, "pytest", "test_real_after_quoted"),
        (3, "vitest", "test_real_on_the_next_line"),
    ]


def test_a_live_name_after_a_citaba_mention_on_a_continuation_line_is_extracted(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`citaba` excluye SOLO el nombre que gobierna -- el backtick que le sigue
    inmediatamente --, no el resto de la linea. Un nombre vivo despues de la
    historia sigue siendo la cita (RELIABILITY-002 a)."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_",
        "  antes citaba `test_old_one`; ahora `test_new_one`.",
        "",
        "- _Verificación pytest (integración):_",
        "  (Previously: citaba `test_old_two`, renombrado a `test_new_two`)",
    )

    assert got == [(1, "pytest", "test_new_one"), (4, "pytest", "test_new_two")]


def test_citaba_in_a_marker_body_without_a_governed_name_does_not_block_the_continuation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un `citaba` que no gobierna ningun nombre (le sigue prosa, no un backtick)
    no le niega la continuacion al cuerpo (RELIABILITY-002 b). Y en la propia
    linea del marcador, el nombre gobernado se excluye y el vivo de despues es
    la cita; si el unico nombre es el gobernado, no hay cita ni continuacion."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_ la redacción anterior citaba la capa equivocada; ahora:",
        "  `test_the_live_one`",
        "",
        "- _Verificación pytest:_ antes citaba `test_old_same_line`; ahora `test_new_same_line`",
        "",
        "- _Verificación pytest:_ **SIN VERIFICAR.** Lo citaba `test_retired_same_line`.",
        "  `test_not_its_body`",
    )

    assert got == [(1, "pytest", "test_the_live_one"), (4, "pytest", "test_new_same_line")]


def test_the_line_that_resolves_a_citaba_mention_ends_the_continuation(
    checker: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cuando el nombre gobernado por `citaba` aparece, la continuacion termina en
    ESA linea: lo que sigue abajo es el relato del test retirado, no la cita.
    Caso real: `auto-instrumentation` ("Lo citaba `a` (que a su vez venia
    renombrado desde `b`)"), donde `b` es OTRO nombre retirado."""
    got = _collect_at(
        checker,
        tmp_path,
        monkeypatch,
        "- _Verificación pytest:_ **SIN VERIFICAR.** Lo citaba",
        "  `test_retired` (que a su vez venía renombrado",
        "  desde `test_older_retired`), y no encola nada.",
    )

    assert got == []
