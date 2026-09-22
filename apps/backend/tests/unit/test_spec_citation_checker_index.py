"""El indice del gate de citas no puede ser mas angosto que el runner (task 5.2).

POR QUE EXISTE
--------------
`scripts/check-spec-citations.py` convierte en gate el control mas barato que
tiene este repo: grepear cada nombre de test citado por un spec contra el codigo.
Su modo de falla propio NO es fallar de mas -- es **fallar de menos**: si su
indice de tests es mas angosto que el del runner, un test vivo figura colgado, y
la deuda reportada incluye citas perfectamente sanas. Su propio docstring ya
documenta dos instancias de esa clase (el `it.each` perdido y la raiz del
frontend), y las dos volvieron a aparecer medidas sobre este ciclo:

1. `it.each<[T, U]>([...])("titulo", ...)` -- con **parametro generico** entre
   `.each` y el parentesis -- no matcheaba. Es la forma que usa el test de los
   siete estados de sincronizacion.
2. El indice barria `apps/frontend/tests`, pero `vitest.config.ts` tiene raiz en
   `apps/frontend`: `types/`, `lib/chat/` y `components/atoms/` quedaban
   invisibles, y ahi vive el test de tipos del conjunto cerrado de `SyncStatus`.

Ambos casos se ven EXACTAMENTE igual que una cita genuinamente colgada, que es
justo lo que este archivo existe para impedir.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REPO_ROOT = _BACKEND_DIR.parents[1]  # repository root
_CHECKER = _REPO_ROOT / "scripts" / "check-spec-citations.py"
_FRONTEND = _REPO_ROOT / "apps" / "frontend"

#: Lo que el runner de vitest NO mira. Si esta lista se queda corta, el test de
#: paridad de abajo se vuelve lento, no incorrecto.
_NOT_SOURCE = {
    "node_modules",
    ".next",
    "coverage",
    "playwright-report",
    "test-results",
    "dist",
    "build",
}


@pytest.fixture(scope="module")
def checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_citation_checker_under_test", _CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_index_sees_a_vitest_test_declared_with_it_each_and_a_generic(
    checker: ModuleType,
) -> None:
    """`it.each<[SyncStatus, string]>([...])("test_...")` es un test vivo.

    Se afirma sobre el INDICE, no sobre el archivo: lo que estaba roto era el
    regex, y un grep del archivo pasaria igual con el regex viejo.
    """
    titles = checker.build_js_index()
    prefix = "test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state"
    assert any(t.startswith(prefix) for t in titles), (
        "el indice no ve los titulos declarados con `it.each<...>(...)`; "
        "un test vivo va a figurar como cita colgada"
    )


def test_the_index_sees_an_it_each_whose_argument_has_nested_parentheses(
    checker: ModuleType,
) -> None:
    """`it.each(XS.map((x) => [x]))("test_...")` es un test VIVO.

    Es la misma familia que el `it.each<...>` de arriba, con otra raiz: el
    grupo que consumia el argumento de `.each` era `[^)]*`, que NO puede
    cruzar un parentesis anidado. `NAV_ORDER.map((href) => [href])` tiene
    dos niveles, asi que el titulo quedaba fuera del indice y su cita
    figuraba colgada -- el gate FALLO con ella siendo un test que corre.

    Se afirma sobre el INDICE y no sobre el archivo, por el mismo motivo
    que el test de arriba: un grep del archivo pasa igual con el regex roto.
    """
    titles = checker.build_js_index()
    prefix = "test_every_user_menu_entry_closes_the_menu_on_navigation"
    assert any(t.startswith(prefix) for t in titles), (
        "el indice no ve los titulos de `it.each(...)` cuyo argumento lleva "
        "parentesis anidados; un test vivo va a figurar como cita colgada"
    )


def test_the_index_covers_every_vitest_file_the_runner_covers(checker: ModuleType) -> None:
    """Paridad de cobertura con `vitest.config.ts`, cuya raiz es `apps/frontend`.

    Se cuenta por ARCHIVOS y no por nombres: un indice que pierde un archivo
    entero produce exactamente la misma salida que uno completo, que es el
    defecto del grep truncado con `head` trasladado a este instrumento.
    """
    runner_files = {
        p
        for p in _FRONTEND.rglob("*.test.ts*")
        if not _NOT_SOURCE & set(p.relative_to(_FRONTEND).parts)
    }
    indexed_root = checker.FRONTEND_TESTS
    missed = sorted(
        p.relative_to(_REPO_ROOT).as_posix() for p in runner_files if indexed_root not in p.parents
    )
    assert missed == [], (
        f"archivos de test que el runner corre y el indice no mira: {missed}. "
        "Cada test que vive ahi va a figurar como cita colgada."
    )


def test_a_name_that_exists_only_outside_the_old_root_resolves(checker: ModuleType) -> None:
    """No vacuidad de la paridad: un nombre concreto de `types/api.test.ts`.

    Si la paridad se cumpliera por casualidad (p. ej. porque la lista de
    exclusiones se comio todo), este test seguiria rojo.
    """
    assert (_FRONTEND / "types" / "api.test.ts").exists()
    assert checker.resolves(
        "test_sync_status_type_rejects_a_value_outside_the_closed_set",
        checker.build_python_index(),
        checker.build_js_index(),
        checker.build_module_stems(),
    )
