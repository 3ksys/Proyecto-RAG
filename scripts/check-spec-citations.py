#!/usr/bin/env python
"""Verifica que cada test citado por un spec exista de verdad en el arbol.

POR QUE EXISTE
--------------
El typecheck atrapa el import colgado; nada atrapa el MUST colgado. Un
requirement que cita `_Verificacion pytest:_ test_algo` y cuyo test no existe
se ve EXACTAMENTE igual que uno verificado, y ninguna suite verde lo delata.
Este repo acumula ocho instancias de esa clase, y el `CLAUDE.md` ya nombra el
control -- grepear cada nombre citado contra el codigo -- como el mas barato
que hay. Era manual, asi que se corria cuando alguien se acordaba. Esto lo
convierte en gate.

MODO BASELINE (importante)
--------------------------
El repo arranca con deuda preexistente. Un gate duro desde el dia uno fallaria
en la primera corrida y se terminaria desactivando, que es peor que no tenerlo.
Por eso:

  - `--update-baseline` congela los no-resueltos de HOY en un archivo.
  - Las corridas siguientes fallan SOLO si aparece una cita nueva sin resolver.
  - Una cita que se arregla y sale del baseline no se puede volver a agregar
    sin regenerarlo a proposito.

Asi el gate protege contra REGRESION sin exigir pagar la deuda de golpe.

LOS TRES FALSOS POSITIVOS QUE EL REPO YA DOCUMENTA
--------------------------------------------------
1. Una cita puede nombrar un instrumento que NO PUEDE hacer el trabajo -- un
   test de vitest para aseverar la forma de una interfaz de TypeScript, que se
   borra en compilacion. El requirement puede estar verificado por otro medio
   (el typecheck) y la cita sigue siendo mala. No se puede detectar
   automaticamente: se marca como no-resuelta y se decide a mano.
2. Un regex de `test_\\w+` levanta tambien NOMBRES DE ARCHIVO y de FIXTURE como
   si fueran funciones. Aca se indexan solo `def test_...` reales, y las
   fixtures quedan afuera porque no empiezan con `test_` salvo excepcion.
3. Un indice construido con `it("...")` PIERDE los `it.each(...)("...")`, y esos
   son tests vivos. Medido: con el indice ingenuo figuraba colgado un test que
   existe. El patron de abajo cubre it/test x each/skip/only/todo/fixme/concurrent.

LOS MODOS DE FALSO POSITIVO -- ampliado tras una auditoria (2026-09-09)
-----------------------------------------------------------------------
La primera version documentaba TRES. Una auditoria de las 116 citas encontro
otros tres, y dos eran graves. Se anotan todos porque el patron se repite: el
indice del checker termina siendo mas ANGOSTO que la realidad que mide.

4. LA CITA LLEVA MAS DE UN NOMBRE, y solo el primero es la cita. Este repo
   documenta de donde vino un rename en la MISMA linea:
     _Verificacion pytest:_ `test_vivo` (file:line) -- (Previously: citaba `test_viejo`)
   Cosechar todos los backticks castigaba exactamente la higiene que este gate
   existe para fomentar: cuanto mejor documentado el spec, mas ruido generaba.
   Eran 24 de 118. Se toma SOLO el primer nombre, no 'cualquiera que resuelva':
   cuando el rename ya aterrizo y el nombre stale quedo PRIMERO, se sigue
   marcando, que es un verdadero positivo. Verificado sobre los tres casos.

5. EL INDICE DEL FRONTEND ESTABA MAS ANGOSTO QUE EL RUNNER. Apuntaba a
   `apps/frontend/tests`, pero `vitest.config.ts` incluye `**/*.test.{ts,tsx}`
   con raiz en `apps/frontend`. Habia tests vivos invisibles en `types/`,
   `lib/chat/` y `components/atoms/`. Es LA MISMA CLASE de bug que el `it.each`
   del punto 3, que este mismo docstring celebraba haber arreglado.
   Tambien se indexan los titulos de `describe(...)`: `vitest -t` los corre y
   al menos un spec cita uno.

6. LA CITA PUEDE NOMBRAR UN ARCHIVO SIN EXTENSION. El filtro por extension
   atrapaba `foo.py` pero no `test_parsers_do_not_sanitize_nul_themselves`,
   que es un modulo real con tres tests. Se resuelve tambien contra los
   nombres de archivo de test.

Queda SIN resolver, reportado por la auditoria y NO reproducido: que
`JS_TITLE_RE` con DOTALL pueda fabricar titulos partidos por un salto de linea.
Al medirlo dio cero. Se deja anotado por si reaparece.

EL MODO DE FALSO NEGATIVO DE LAS CITAS MULTILINEA (abierto 2026-09-17, cerrado 2026-10-21)
-----------------------------------------------------------------------------------------
Todo lo de arriba son modos de FALSO POSITIVO: citas vivas que el checker
marcaba colgadas. Este es el contrario, y es peor, porque un falso negativo se
ve exactamente igual que "OK: ninguna cita nueva sin resolver".

`collect_citations()` corria `CITATION_RE` LINEA POR LINEA. Cuando el marcador
`_Verificacion vitest:_` quedaba SOLO en su linea y los nombres iban en la
continuacion -- que es como el formateo de markdown parte las citas largas --
el grupo capturado era la cadena VACIA y la cita ENTERA quedaba fuera del
corpus. Y con el calificador partido (`(...` en una linea, `...):_` en la
siguiente) el marcador ni siquiera matcheaba. Medido el 2026-09-17: ~102 citas
con el grupo vacio; el 2026-10-21, ademas, 14 calificadores partidos.

Se dejo abierto a proposito y se cerro con el procedimiento que este docstring
fijaba: extender el colector, correr `--all`, triagear los nuevos uno por uno, y
recien ahi tocar el baseline. Ahora (`_citation_at`):

  - Si el cuerpo de la linea del marcador no tiene NINGUN nombre entre
    backticks, se sigue leyendo en las lineas de abajo hasta un corte (linea en
    blanco, item de lista, encabezado, `**GIVEN/WHEN/THEN/AND**`, fence u otro
    marcador) o hasta `MAX_CONTINUATION_LINES`. La cita se reporta en la linea
    del MARCADOR, asi que las claves del baseline no se mueven.
  - Un calificador abierto al final de la linea se une con las siguientes
    hasta que cierre en `):_`, con el mismo tope.
  - Un cuerpo que YA trae nombres se trata exactamente como antes: la linea de
    abajo no se mira, aunque el primer nombre no sea `test_...`.

El triage del 2026-10-21 (+103 citas visibles, 2008 -> 2111) dejo dos falsos
positivos del colector, y se cerraron en el colector, no en el baseline:

7. UN MARCADOR ENTRE BACKTICKS ES UNA MENCION. Una nota que dice "la base tiene
   8 lineas `_Verificacion pytest:_`" no es una cita: NO produce ninguna, ni con
   un nombre en su propia linea ni por continuacion. Si en la misma linea hay
   despues un marcador REAL, la cita es de ese (su herramienta, su cuerpo, su
   continuacion). Un marcador cuenta como citado si el caracter anterior es un
   backtick. La primera version solo le negaba la continuacion y seguia
   extrayendo los nombres de su linea: el GIVEN de un scenario que mencionaba el
   marcador y un `test_` de ejemplo fabricaba una cita colgada (2026-10-21).
8. `citaba` ES HISTORIA, NO CITA. "**SIN VERIFICAR.** Lo citaba `test_viejo`"
   nombra el test RETIRADO de un scenario declarado sin verificar. Se excluye
   SOLO el nombre que `citaba` GOBIERNA: el backtick que le sigue
   inmediatamente, aunque caiga en la linea de abajo ("Lo citaba" al final de
   una linea, el nombre al principio de la siguiente). Es la misma convencion
   que `(Previously: citaba ...)` del punto 4. Eran 5 citas colgadas fabricadas.
     - Un nombre vivo DESPUES de la historia, en la misma linea, sigue siendo
       la cita ("antes citaba `a`; ahora `b`" cita `b`).
     - Un `citaba` que no gobierna ningun nombre (le sigue prosa: "citaba la
       capa equivocada") no le niega la continuacion al cuerpo.
     - La linea donde aparece el nombre gobernado TERMINA la continuacion: lo
       de abajo es el relato del test retirado ("venia renombrado desde `c`",
       otro nombre muerto), no la cita. Si el marcador trae en su propia linea
       solo el nombre gobernado, no hay cita ni continuacion.
   La primera version cortaba la linea entera en `citaba` y le negaba la
   continuacion a todo cuerpo que lo dijera: un nombre vivo despues de la
   historia, o en la linea de abajo de un `citaba` sin nombre, se perdia en
   silencio. Sobre el arbol del 2026-10-21 no habia ninguna instancia; el
   corpus no cambio con el arreglo.
   Lo que la regla NO ve, a proposito: "citaba `a`; ahora" con el nombre vivo
   recien en la linea de abajo. La linea que resuelve la historia termina la
   continuacion, y distinguir ese caso del relato de arriba exige leer prosa.

Lo que SIGUE sin verse, a proposito: una linea cuyo cuerpo trae un backtick que
NO es un test (`level-access-grants`, `ChatPanel.test.tsx`) y el `test_...` en
la linea de abajo. Es la regla de arriba -- un cuerpo con nombres no cambia --
y el remedio sigue siendo de ESCRITURA: poner el nombre del test PRIMERO en
la MISMA linea que `_Verificacion <tool>:_`, aunque la linea quede larga.


Uso:
    python scripts/check-spec-citations.py                  # gate (respeta baseline)
    python scripts/check-spec-citations.py --all            # reporta TODO, ignora baseline
    python scripts/check-spec-citations.py --update-baseline
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SPECS = REPO / "openspec" / "specs"
BASELINE = REPO / "openspec" / "specs" / ".citation-baseline.json"

BACKEND_TESTS = REPO / "apps" / "backend" / "tests"
FRONTEND_TESTS = REPO / "apps" / "frontend"
#: Lo que NO es fuente. `FRONTEND_TESTS` es la raiz del RUNNER (`vitest.config.ts`
#: incluye `**/*.test.{ts,tsx}` con raiz en `apps/frontend`), asi que sin podar
#: esto el indice recorreria `node_modules` entero. Medido: apuntar a
#: `apps/frontend/tests` dejaba fuera `types/`, `lib/chat/` y
#: `components/atoms/` -- 3 archivos y 51 titulos, entre ellos el test de tipos
#: de `SyncStatus`, que figuraba como cita colgada siendo un test vivo.
_NOT_SOURCE = {
    "node_modules",
    ".next",
    "coverage",
    "playwright-report",
    "test-results",
    "dist",
    "build",
    "__pycache__",
}

# Citas TIPADAS unicamente. `_Verificacion:_` a secas suele citar un comando de
# shell, no un test, y no es verificable por este medio.
# Entre la herramienta y `:_` se admite UN calificador entre parentesis
# (`pytest (unit):_`, `pytest (integracion, testcontainers):_`). Sin el, esas
# lineas no matcheaban y la cita desaparecia del corpus: 161 citas en 17 specs
# que el gate daba por OK sin mirarlas (2026-10-21). Los grupos no cambian: 1 es
# la herramienta y 2 el cuerpo, con o sin calificador.
CITATION_RE = re.compile(
    r"_Verificaci[oó]n\s+(pytest|vitest|playwright)\s*(?:\([^)]*\))?\s*:_\s*(.*)",
    re.IGNORECASE,
)
#: Tope de lineas que se miran DESPUES del marcador: para buscar el cuerpo de una
#: cita cuyo marcador quedo solo en su linea, y para cerrar un calificador partido.
MAX_CONTINUATION_LINES = 4

# Los nombres van entre backticks. Una linea puede citar varios.
NAME_RE = re.compile(r"`([A-Za-z_][\w.\-]*)`")

# Un marcador cuyo calificador quedo ABIERTO al final de la linea: el `)` y el
# `:_` caen en la linea siguiente (14 casos en `openspec/specs` el 2026-10-21).
SPLIT_QUALIFIER_RE = re.compile(
    r"_Verificaci[oó]n\s+(?:pytest|vitest|playwright)\s*\([^)]*$",
    re.IGNORECASE,
)
# Donde termina el cuerpo de una cita que sigue en las lineas de abajo: linea en
# blanco, item nuevo de lista (`- `, `* `, `+ `, `1. `), encabezado, linea
# `**GIVEN/WHEN/THEN/AND**`, fence de codigo, u otro marcador `_Verificacion`.
CONTINUATION_STOP_RE = re.compile(
    r"""^\s*(?:
        $                                   # linea en blanco
        | [-*+]\s                           # bullet
        | \d+[.)]\s                         # item numerado
        | \#                                # encabezado
        | \*\*(?:GIVEN|WHEN|THEN|AND)\*\*   # paso de escenario
        | (?:```|~~~)                       # fence
    )
    | _Verificaci[oó]n                      # otro marcador, en cualquier lugar
    """,
    re.VERBOSE | re.IGNORECASE,
)
# `citaba` cuenta la HISTORIA de una cita (un test retirado o que nunca existio),
# no la cita: es la misma convencion que `(Previously: citaba ...)`. Sin esto la
# continuacion levantaba como cita el nombre viejo de un scenario declarado
# **SIN VERIFICAR.** (2026-10-21: 5 casos en `auto-instrumentation` y
# `semantic-retrieval`). El grupo 1 es el nombre que GOBIERNA: el backtick que le
# sigue inmediatamente (en el cuerpo ya unido, el salto de linea es un espacio).
# Solo ese nombre se excluye; lo que va despues sigue contando.
HISTORICAL_MENTION_RE = re.compile(r"\bcitaba\b(\s*`[A-Za-z_][\w.\-]*`)?", re.IGNORECASE)

PY_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+(test_\w+)", re.MULTILINE)

# it / test, con o sin .each(...) / .skip / .only / .todo / .fixme / .concurrent,
# y con comilla simple, doble o backtick. El `.each` lleva parentesis en el medio,
# por eso el grupo opcional no-greedy.
JS_TITLE_RE = re.compile(
    r"""\b(?:it|test|describe)                     # it | test
        (?:\.(?:each|skip|only|todo|fixme|concurrent|failing))*   # modificadores encadenados
        (?:\s*<[^;{}()]*>)?              # el <T> de `it.each<[A, B]>` -- sin esto el
                                          # titulo queda fuera del indice y su cita
                                          # figura colgada siendo un test vivo
        (?:\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?  # el (...) de .each, con hasta
                                          # DOS niveles de parentesis anidados: sin eso,
                                          # `it.each(XS.map((x) => [x]))` no entra al indice
                                          # y su cita figura colgada siendo un test VIVO
        \s*\(\s*                          # apertura de la llamada
        (['"`])(.+?)\1                    # el titulo
    """,
    re.VERBOSE | re.DOTALL,
)


def _read(p: Path) -> str:
    # newline="" preserva el EOL; este repo mezcla CRLF y LF POR ARCHIVO.
    with io.open(p, encoding="utf-8", newline="", errors="replace") as f:
        return f.read()


def build_module_stems() -> set[str]:
    """Nombres de ARCHIVO de test, sin extension.

    Una cita puede nombrar un MODULO entero en vez de una funcion:
    `test_parsers_do_not_sanitize_nul_themselves` es un archivo real con tres
    tests adentro. El filtro por extension no lo agarraba porque la cita no la
    lleva, y el checker lo reportaba como funcion colgada.
    """
    stems: set[str] = set()
    for root in (BACKEND_TESTS, FRONTEND_TESTS):
        if not root.exists():
            continue
        for p in root.rglob("test_*.py"):
            if not _NOT_SOURCE & set(p.parts):
                stems.add(p.stem)
    return stems


def build_python_index() -> set[str]:
    names: set[str] = set()
    for p in BACKEND_TESTS.rglob("test_*.py"):
        if "__pycache__" in p.parts:
            continue
        names.update(PY_DEF_RE.findall(_read(p)))
    return names


def _source_files(root: Path) -> Iterator[Path]:
    """Recorre PODANDO. Filtrar despues de recorrer no sirve: con la raiz del
    runner, `node_modules` son cientos de miles de archivos."""
    if not root.exists():
        return
    stack = [root]
    while stack:
        current = stack.pop()
        for p in current.iterdir():
            if p.name in _NOT_SOURCE:
                continue
            if p.is_dir():
                stack.append(p)
            elif p.suffix in {".ts", ".tsx", ".js", ".jsx"}:
                yield p


def build_js_index() -> set[str]:
    names: set[str] = set()
    for p in _source_files(FRONTEND_TESTS):
        for _q, title in JS_TITLE_RE.findall(_read(p)):
            names.add(title)
    return names


def _strip_historical(body: str) -> tuple[str, bool]:
    """-> (cuerpo sin los nombres que gobierna `citaba`, si gobernaba alguno)."""
    governed = False

    def drop(m: re.Match[str]) -> str:
        nonlocal governed
        if m.group(1) is None:
            return m.group(0)
        governed = True
        return "citaba"

    return HISTORICAL_MENTION_RE.sub(drop, body), governed


def _is_quoted(text: str, start: int) -> bool:
    """Un marcador precedido por un backtick es una MENCION en codigo inline."""
    return start > 0 and text[start - 1] == "`"


def _first_real_marker(text: str) -> re.Match[str] | None:
    """El primer marcador NO citado de `text`. Una mencion entre backticks no se
    lleva la linea: se sigue buscando un marcador real mas adelante."""
    m = CITATION_RE.search(text)
    while m is not None and _is_quoted(text, m.start()):
        m = CITATION_RE.search(text, m.start() + 1)
    return m


def _citation_at(lines: list[str], idx: int) -> tuple[str, str] | None:
    """-> (herramienta, cuerpo) si `lines[idx]` abre una cita tipada, o None.

    El cuerpo se busca en la propia linea; si ahi no hay ningun nombre entre
    backticks, sigue en las lineas de abajo hasta un corte o hasta el tope. Un
    cuerpo que ya trae nombres se devuelve tal cual: la linea de abajo no se mira.
    """
    line = lines[idx]
    after = idx + 1  # primera linea que todavia no forma parte del marcador
    m = _first_real_marker(line)
    if m is None and SPLIT_QUALIFIER_RE.search(line):
        # Calificador partido: unir con las lineas siguientes hasta que cierre.
        joined = line
        for j in range(idx + 1, min(idx + 1 + MAX_CONTINUATION_LINES, len(lines))):
            joined += " " + lines[j].strip()
            m = _first_real_marker(joined)
            if m is not None:
                after = j + 1
                break
    if m is None:
        return None
    body = m.group(2)
    live, governed = _strip_historical(body)
    if not NAME_RE.findall(live) and not governed:
        for j in range(after, min(after + MAX_CONTINUATION_LINES, len(lines))):
            if CONTINUATION_STOP_RE.search(lines[j]):
                break
            body += " " + lines[j].strip()
            # Se re-evalua sobre el cuerpo UNIDO: un `citaba` al final de una linea
            # gobierna el backtick con que empieza la siguiente.
            live, governed = _strip_historical(body)
            # La linea que trae un nombre vivo, o la que resuelve la historia,
            # termina la continuacion.
            if governed or NAME_RE.findall(live):
                break
    return m.group(1).lower(), live


def collect_citations() -> list[tuple[Path, int, str, str]]:
    """-> (archivo, linea, herramienta, nombre citado)"""
    out: list[tuple[Path, int, str, str]] = []
    for spec in sorted(SPECS.rglob("spec.md")):
        lines = _read(spec).splitlines()
        for i in range(1, len(lines) + 1):
            found = _citation_at(lines, i - 1)
            if found is None:
                continue
            tool, body = found
            for name in NAME_RE.findall(body)[:1]:
                # Los nombres de archivo no son funciones de test (falso positivo 2).
                if name.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".md")):
                    continue
                # Una linea de verificacion suele llevar OTROS backticks ademas del
                # nombre del test: el capability de origen, una palabra SQL, una ruta.
                # En este repo TODO test se llama `test_...`, incluidos los titulos de
                # vitest, que son snake_case por convencion. Exigirlo saca esos falsos
                # positivos sin perder ningun test real.
                if not name.startswith("test_"):
                    continue
                out.append((spec, i, tool, name))
    return out


def resolves(name: str, py: set[str], js: set[str], stems: set[str] | None = None) -> bool:
    if name in py or name in js or (stems and name in stems):
        return True
    # Un titulo puede llevar sufijo descriptivo tras el identificador:
    #   it("test_algo: explicacion de por que", ...)
    # Exacto falla; prefijo resuelve. Se exige separador para no matchear
    # `test_foo` contra `test_foobar`.
    return any(t.startswith(name + ":") or t.startswith(name + " ") for t in js)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="reporta todo, ignora el baseline")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args()

    py, js = build_python_index(), build_js_index()
    stems = build_module_stems()
    citations = collect_citations()

    unresolved = [
        (spec, ln, tool, name)
        for spec, ln, tool, name in citations
        if not resolves(name, py, js, stems)
    ]
    keys = {f"{spec.relative_to(REPO).as_posix()}::{name}" for spec, _, _, name in unresolved}

    print(f"indice: {len(py)} tests pytest, {len(js)} titulos vitest/playwright")
    print(f"citas tipadas: {len(citations)}  |  no resueltas: {len(unresolved)}")

    if args.update_baseline:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        with io.open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
            json.dump(
                {
                    "_comment": (
                        "Deuda preexistente de citas de spec que no resuelven. El gate falla "
                        "solo con citas NUEVAS. Regenerar a proposito con --update-baseline; "
                        "una cita arreglada que se saca de aca no deberia poder volver."
                    ),
                    "unresolved": sorted(keys),
                },
                f,
                indent=2,
                ensure_ascii=False,
            )
            f.write("\n")
        print(f"baseline escrito: {len(keys)} entradas -> {BASELINE.relative_to(REPO)}")
        return 0

    baseline: set[str] = set()
    if BASELINE.exists() and not args.all:
        baseline = set(json.loads(_read(BASELINE)).get("unresolved", []))

    new = sorted(k for k in keys if k not in baseline)
    fixed = sorted(k for k in baseline if k not in keys)

    if fixed:
        print(f"\n{len(fixed)} cita(s) del baseline ya resuelven. Sacalas con --update-baseline:")
        for k in fixed[:20]:
            print(f"  - {k}")

    if args.all:
        for spec, ln, tool, name in sorted(unresolved, key=lambda r: (str(r[0]), r[1])):
            print(f"  {spec.relative_to(REPO).as_posix()}:{ln}  [{tool}]  {name}")
        return 0

    if new:
        print(f"\nFALLA: {len(new)} cita(s) NUEVA(S) sin resolver.")
        print("Un requirement que cita un test inexistente se ve igual que uno verificado.")
        for spec, ln, tool, name in sorted(unresolved, key=lambda r: (str(r[0]), r[1])):
            k = f"{spec.relative_to(REPO).as_posix()}::{name}"
            if k in new:
                print(f"  {spec.relative_to(REPO).as_posix()}:{ln}  [{tool}]  {name}")
        return 1

    print("\nOK: ninguna cita nueva sin resolver.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
