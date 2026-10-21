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

EL MODO DE FALSO NEGATIVO QUE ESTE CHECKER TIENE HOY, Y NO CIERRA (2026-09-17)
-----------------------------------------------------------------------------
Todo lo de arriba son modos de FALSO POSITIVO: citas vivas que el checker
marcaba colgadas. Este es el contrario, y es peor, porque un falso negativo se
ve exactamente igual que "OK: ninguna cita nueva sin resolver".

`collect_citations()` corre `CITATION_RE` LINEA POR LINEA. Cuando el marcador
`_Verificacion vitest:_` queda SOLO en su linea y los nombres van en la
continuacion -- que es como el formateo de markdown parte las citas largas --
el grupo capturado es la cadena VACIA, `NAME_RE` no encuentra nada, y la cita
ENTERA queda fuera del corpus. No falla: desaparece. Por eso tampoco figura en
`.citation-baseline.json`, que solo puede contener lo que el checker vio.

Medido el 2026-09-17 sobre `openspec/specs`: de 1136 citas tipadas visibles,
hay OTRAS **102** con el grupo vacio, o sea nombres que el gate nunca mira.
El caso que lo destapo venia del ciclo `drive-shared-drive-sync`: un rename de
test aterrizado dejaba el spec citando el nombre viejo, y el checker no lo vio
porque el nombre estaba en la linea de abajo.

NO se cierra en este commit A PROPOSITO. Consumir las continuaciones agrega
~102 citas al corpus de golpe; las que no resuelvan hacen fallar el gate y
obligan a regenerar el baseline, que es mezclar "arreglar el checker" con
"perdonar deuda nueva sin triage". Cerrarlo es un cambio propio: extender el
colector a parrafo, correr `--all`, triagear los nuevos no-resueltos UNO POR
UNO, y recien ahi `--update-baseline`.

Mientras tanto, la defensa barata es de ESCRITURA: poner el nombre del test en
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
# Los nombres van entre backticks. Una linea puede citar varios.
NAME_RE = re.compile(r"`([A-Za-z_][\w.\-]*)`")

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


def collect_citations() -> list[tuple[Path, int, str, str]]:
    """-> (archivo, linea, herramienta, nombre citado)"""
    out: list[tuple[Path, int, str, str]] = []
    for spec in sorted(SPECS.rglob("spec.md")):
        for i, line in enumerate(_read(spec).splitlines(), start=1):
            m = CITATION_RE.search(line)
            if not m:
                continue
            tool = m.group(1).lower()
            for name in NAME_RE.findall(m.group(2))[:1]:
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
