#!/usr/bin/env python3
"""Escribe y audita las filas de `openspec/metrics/sdd-cycle-times.jsonl`.

Existe porque el archivo se llenaba tipeando JSON a mano, y todo campo que dependa de que
alguien lo recuerde se llena mal o no se llena. Medido: sobre 150 filas, solo 10 tenian un
`effort` real; el resto quedaba en `None` o en la cadena `"default"`.

Dos subcomandos:

  add     — agrega una fila. `effort`, `date` y `session_id` se ESTAMPAN del entorno, no se
            tipean. No existe un flag `--wall-clock-min`: el wall clock se DERIVA de
            `--duration-ms`, que es el dato que trae la notificacion del agente. Una
            autoestimacion no puede entrar aunque se quiera.

  health  — imprime la cobertura de los campos que hacen atribuible la comparacion. Con
            `--strict` sale con codigo 1 si alguna fila desde EFFORT_MANDATORY_FROM incumple,
            que es lo que la convierte en un gate y no en una sugerencia.

Por que el effort se puede estampar y el modelo no: `CLAUDE_EFFORT` (y `effortLevel` en
`~/.claude/settings.json`) exponen el effort de la sesion. **El modelo no esta expuesto en
ninguna variable ni archivo de configuracion**, verificado el 2026-09-02, asi que `--agent`
es obligatorio y tiene que traerlo entre parentesis.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import pathlib
import re
import sys

# Rutas ancladas al repo, no al cwd: la tarea del Taskfile corre con
# `uv run --directory apps/backend`. Mismo idiom que scripts/validate-ci-yaml.py:51.
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
LEDGER = REPO_ROOT / "openspec" / "metrics" / "sdd-cycle-times.jsonl"

EFFORT_VALIDOS = ("low", "medium", "high", "xhigh")

# Desde esta fecha el `effort` real es obligatorio, y es el DIA SIGUIENTE al que se instrumento
# esto a proposito: 19 filas del 2026-09-02 se escribieron antes de que la regla existiera, y
# gatearlas obligaria a backfillear un dato que ya nadie puede recuperar. La regla aplica hacia
# adelante. Las anteriores se dejan como estan: 82 no tienen el campo (el README lo documenta) y
# otras lo tienen en `"default"` porque se creia que no era observable.
EFFORT_MANDATORY_FROM = "2026-09-03"

LANES = ("chico", "medio", "grande")

LEVERS_VIGENTES = (
    "1_docker_up",
    "2_suite_once",
    "3_big_batches",
    "4_lanes",
    "5_group_grande",
    "6_scoped_mutation",
    "7_design_resolved_before_delegating",
    # Agregadas el 2026-09-02 para medir la paralelizacion. Van SEPARADAS a proposito: una
    # sola palanca las haria inatribuibles. Paralelizar lectura tiene riesgo cero y costo de
    # merge cero, y su unico modo de falla es olvidarse. Paralelizar escritores puede PERDER
    # tiempo, porque alguien paga el merge. Juntas, un ciclo donde la lectura ayudo y la
    # escritura perjudico netearia en "sin efecto" y se concluiria mal.
    "8_parallel_readonly",
    "9_parallel_writers",
)

# Palancas cuya declaracion exige detalle en la nota. Un "paralelizamos" sin decir cuantos
# agentes ni si hubo costo de merge no es atribuible, y este archivo existe para atribuir.
LEVERS_QUE_EXIGEN_NOTA = ("9_parallel_writers",)


def effort_del_entorno() -> tuple[str | None, str]:
    """Devuelve (effort, de-donde-salio). No inventa: si no lo encuentra, devuelve None."""
    v = os.environ.get("CLAUDE_EFFORT")
    if v:
        return v.strip().lower(), "$CLAUDE_EFFORT"

    cfg = pathlib.Path.home() / ".claude" / "settings.json"
    try:
        d = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, "no encontrado"
    v = d.get("effortLevel")
    if isinstance(v, str) and v.strip():
        return v.strip().lower(), f"{cfg}:effortLevel"
    return None, "no encontrado"


def leer_filas() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(l) for l in io.open(LEDGER, encoding="utf-8") if l.strip()]


def cmd_add(args: argparse.Namespace) -> int:
    if args.effort:
        effort, origen = args.effort.strip().lower(), "--effort (explicito)"
    else:
        effort, origen = effort_del_entorno()

    if effort is None:
        print(
            "ERROR: no se pudo determinar el effort del entorno.\n"
            "  Ni $CLAUDE_EFFORT ni ~/.claude/settings.json:effortLevel tienen valor.\n"
            "  Pasalo con --effort, pero solo si lo SABES: este campo existe para atribuir\n"
            "  la comparacion entre ciclos, y un valor inventado la envenena.",
            file=sys.stderr,
        )
        return 2

    if effort not in EFFORT_VALIDOS:
        print(
            f"ERROR: effort {effort!r} no esta en {EFFORT_VALIDOS}.\n"
            f"  Origen: {origen}. Si el harness cambio los nombres, actualiza EFFORT_VALIDOS.",
            file=sys.stderr,
        )
        return 2

    if "(" not in args.agent or ")" not in args.agent:
        print(
            f"ERROR: --agent {args.agent!r} no trae el modelo entre parentesis.\n"
            "  El modelo NO es observable desde el entorno, asi que hay que declararlo.\n"
            '  Formato: "rol (modelo)", por ejemplo "sdd-apply (sonnet)".',
            file=sys.stderr,
        )
        return 2

    fila: dict[str, object] = {
        "change": args.change,
        "date": args.date or dt.date.today().isoformat(),
        "lane": args.lane,
        "effort": effort,
        "phase": args.phase,
        "agent": args.agent,
    }

    if args.levers:
        levers = [x.strip() for x in args.levers.split(",") if x.strip()]
        desconocidas = [x for x in levers if x not in LEVERS_VIGENTES]
        if desconocidas:
            print(
                f"ERROR: palancas no reconocidas: {desconocidas}\n"
                f"  Vigentes: {LEVERS_VIGENTES}\n"
                "  Si se agrego una palanca nueva, actualiza LEVERS_VIGENTES y CLAUDE.md.",
                file=sys.stderr,
            )
            return 2

        exigen = [x for x in levers if x in LEVERS_QUE_EXIGEN_NOTA]
        if exigen and not args.note.strip():
            print(
                f"ERROR: {exigen} exige --note con detalle.\n"
                "  Decir 'paralelizamos' sin cuantos agentes corrieron, sobre que\n"
                "  archivos y si hubo costo de merge no es atribuible, y este archivo\n"
                "  existe para atribuir.",
                file=sys.stderr,
            )
            return 2
        fila["levers"] = levers

    if args.no_measurement:
        if not args.why:
            print(
                "ERROR: --no-measurement exige --why.\n"
                "  Una fila sin numeros es valida (un orquestador no ve su propio wall clock),\n"
                "  pero tiene que decir por que, o es indistinguible de un olvido.",
                file=sys.stderr,
            )
            return 2
        fila["wall_clock_min"] = None
        fila["subagent_tokens"] = None
        fila["tool_uses"] = None
        fila["note"] = f"SIN MEDICION: {args.why} || {args.note}"
    else:
        if args.duration_ms is None:
            print(
                "ERROR: falta --duration-ms.\n"
                "  El wall clock se DERIVA de duration_ms, que viene en la notificacion del\n"
                "  agente. No hay flag para pasarlo a mano: cuando se le pidio a un agente que\n"
                "  estimara el suyo, sobredeclaro 38%, y una autoestimacion indistinguible de\n"
                "  una medicion envenena lo unico para lo que existe este archivo.\n"
                "  Si de verdad no hay medicion, usa --no-measurement --why '...'.",
                file=sys.stderr,
            )
            return 2
        fila["wall_clock_min"] = round(args.duration_ms / 60000, 1)
        fila["subagent_tokens"] = args.subagent_tokens
        fila["tool_uses"] = args.tool_uses
        fila["note"] = f"MEDICION REAL (duration_ms {args.duration_ms}). {args.note}"

    fila["session_id"] = os.environ.get("CLAUDE_CODE_SESSION_ID") or None

    raw = LEDGER.read_bytes() if LEDGER.exists() else b""
    eol = "\r\n" if b"\r\n" in raw else "\n"
    if raw and not raw.endswith(eol.encode()):
        with open(LEDGER, "ab") as f:
            f.write(eol.encode())
    with open(LEDGER, "ab") as f:
        f.write((json.dumps(fila, ensure_ascii=True) + eol).encode("utf-8"))

    print(f"OK  fila agregada a {LEDGER.relative_to(REPO_ROOT)}")
    print(f"    effort={effort}  (origen: {origen})")
    if not args.no_measurement:
        print(f"    wall_clock_min={fila['wall_clock_min']} derivado de duration_ms")
    return 0


def cmd_health(args: argparse.Namespace) -> int:
    filas = leer_filas()
    if not filas:
        print("no hay filas")
        return 0

    tot = len(filas)
    usable = [r for r in filas if r.get("effort") in EFFORT_VALIDOS]
    con_levers = [r for r in filas if r.get("levers")]

    print(f"filas: {tot}")
    print(f"  effort atribuible (uno de {EFFORT_VALIDOS}): "
          f"{len(usable)} ({len(usable) / tot * 100:.0f}%)")
    print(f"  levers declaradas: {len(con_levers)} ({len(con_levers) / tot * 100:.0f}%)")

    ult = filas[-args.tail:]
    u = sum(1 for r in ult if r.get("effort") in EFFORT_VALIDOS)
    lv = sum(1 for r in ult if r.get("levers"))
    print(f"  en las ultimas {len(ult)}: effort {u}, levers {lv}")

    nuevas = [r for r in filas if str(r.get("date", "")) >= EFFORT_MANDATORY_FROM]
    malas = [r for r in nuevas if r.get("effort") not in EFFORT_VALIDOS]

    print(f"\ndesde {EFFORT_MANDATORY_FROM}: {len(nuevas)} filas, "
          f"{len(nuevas) - len(malas)} con effort atribuible")

    if malas:
        print(f"\n{len(malas)} fila(s) incumplen:")
        for r in malas:
            print(f"  - {r.get('change')} / {str(r.get('phase'))[:48]!r} "
                  f"-> effort={r.get('effort')!r}")

    # Integridad de la MEDICION, no de los campos: una fila puede tener effort y levers
    # y aun asi mentir en el wall clock. El cociente tokens/minuto lo delata porque los
    # tokens NO se inflan cuando el reloj si --el caso real es un `task-id` que notifica
    # dos veces y la segunda cronometra un bucle de espera muerto--.
    sospechosas = []
    porfase: dict[str, list[tuple[float, dict]]] = {}
    for r in filas:
        wc, tk = r.get("wall_clock_min"), r.get("subagent_tokens")
        if es_inline(r) or not wc or not tk:
            continue
        porfase.setdefault(norm_phase(r.get("phase")), []).append((tk / wc, r))
    for fase, pares in sorted(porfase.items()):
        if len(pares) < N_MINIMO:
            continue  # sin mediana confiable no hay contra que comparar
        med = mediana([t for t, _ in pares])
        for tasa, r in pares:
            if tasa < med * PISO_TOK_MIN:
                sospechosas.append((fase, tasa, med, r))

    if sospechosas:
        print(f"\n{len(sospechosas)} fila(s) con WALL CLOCK SOSPECHOSO "
              f"(tok/min por debajo de 1/3 de la mediana de su fase):")
        for fase, tasa, med, r in sorted(sospechosas, key=lambda x: x[1]):
            print(f"  - {r.get('change')} / {fase}: {tasa:.0f} tok/min "
                  f"vs mediana {med:.0f} -> {r.get('wall_clock_min')} min, "
                  f"{r.get('subagent_tokens')} tokens")
        print("    No es un fallo: puede ser una fila genuinamente lenta (una suite pesada,")
        print("    una espera de I/O real). Pero si se escribio desde una SEGUNDA notificacion")
        print("    del mismo task-id, el reloj cuenta tiempo en el que no se genero nada y la")
        print("    fila no sirve para comparar. Verificar antes de usarla.")

    if args.strict and malas:
        sys.stdout.flush()  # o el mensaje de stderr sale antes del reporte
        print(
            "\nFALLA: hay filas desde la fecha de corte sin un effort atribuible.\n"
            "  Escribilas con `python scripts/metrics.py add`, que lo estampa del entorno.",
            file=sys.stderr,
        )
        return 1

    if args.strict:
        print("\nOK  ninguna fila desde la fecha de corte incumple")
    return 0


# n minimo por celda para que una comparacion signifique algo. No es un umbral estadistico:
# es el piso por debajo del cual este repo ya demostro que el ruido domina. Dos mediciones del
# mismo par de tests, ambas creyendose aisladas, difirieron 1,7x; el span entre extremos fue 2,5x.
N_MINIMO = 3

# Fraccion de la mediana de tok/min de una fase por debajo de la cual una fila se marca
# como wall clock sospechoso. Sale del dato, no de la intuicion: medido sobre el ledger,
# el piso de cada fase esta entre 0,40 y 0,83 de su propia mediana en nueve de once fases,
# y solo las filas ya identificadas como infladas bajan a 0,17-0,18. Un tercio las separa.
PISO_TOK_MIN = 1 / 3

PHASES = (
    "explore", "propose", "spec", "design", "tasks", "apply",
    "review", "correction", "verify", "archive", "gates",
)


def norm_phase(p: str | None) -> str:
    """Normaliza la fase descriptiva al prefijo del enum. Mismo criterio que el README."""
    p = (p or "?").lower()
    return next((k for k in PHASES if p.startswith(k)), p.split()[0][:12] if p.split() else "?")


MODELOS_CONOCIDOS = ("opus", "sonnet", "haiku", "fable")


def modelo_de(agent: str | None) -> str:
    """Busca un token de modelo conocido en cualquier parte del campo `agent`.

    NO se toma lo que haya entre parentesis: las filas historicas traen parentesis
    descriptivos ademas del modelo, por ejemplo
    `apply (sonnet) - s3-c, tarea 5.9 (pantalla usuarios, compartir, primer toast)`.
    Tomar del primer '(' al ultimo ')' devolvia la descripcion entera como si fuera el
    modelo, y `compare` fabricaba 16 celdas en `apply` donde habia 2 modelos reales.

    Devuelve 'varios' si aparece mas de uno y '?' si no aparece ninguno: preferible a
    inventar un nombre que despues se agrupa mal.
    """
    a = (agent or "").lower()
    hits = [m for m in MODELOS_CONOCIDOS if re.search(r"\b" + m, a)]
    if len(hits) == 1:
        return hits[0]
    return "varios" if hits else "?"


def mediana(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    if not n:
        return 0.0
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def es_inline(r: dict) -> bool:
    """True si la fila la produjo el orquestador y no un subagente delegado.

    Importa porque el orquestador SIEMPRE corre Opus: su fila no es una eleccion de modelo
    para la fase, y agrupada junto a las delegadas contamina la comparacion por modelo.

    Dos senales, cualquiera alcanza: que el campo `agent` se declare inline/orquestador, o
    que no haya `subagent_tokens` (un subagente delegado siempre reporta consumo).
    """
    a = (r.get("agent") or "").lower()
    if "inline" in a or "orquestador" in a:
        return True
    return not r.get("subagent_tokens")


def cmd_compare(args: argparse.Namespace) -> int:
    filas = leer_filas()

    # Las filas `cycle` son resumenes de ciclo completo y DUPLICAN las de fase del mismo
    # cambio. El README lo advierte: sumarlas infla el total. Se excluyen siempre.
    filas = [r for r in filas if norm_phase(r.get("phase")) != "cycle"]

    # Solo sirven las filas con effort atribuible Y con medicion real. Una fila sin numeros
    # es valida en el ledger pero no aporta a una comparacion.
    utiles = [
        r for r in filas
        if r.get("effort") in EFFORT_VALIDOS
        and isinstance(r.get("wall_clock_min"), (int, float))
    ]

    # Y se EXCLUYEN las del orquestador inline. El orquestador siempre corre Opus, asi que
    # una fila suya no representa una eleccion de modelo para esa fase. Mezclarlas inflaba
    # `apply/opus` de n=2 a n=5 y movia la mediana de 23,8 a 32,0 min, produciendo la
    # conclusion falsa de que "Opus no es mas lento en apply".
    inline = [r for r in utiles if es_inline(r)]
    utiles = [r for r in utiles if not es_inline(r)]

    print(f"filas totales (sin cycle): {len(filas)}")
    print(f"comparables (delegadas, con effort y medicion): {len(utiles)}")
    if inline:
        print(f"excluidas por ser del orquestador inline: {len(inline)}")

    if not utiles:
        print(
            "\nNo hay ninguna fila comparable todavia.\n"
            "  La tabla de effort/modelo sigue siendo una HIPOTESIS: no la presentes como medida."
        )
        return 0

    celdas: dict[tuple[str, str, str], list[dict]] = {}
    for r in utiles:
        k = (norm_phase(r.get("phase")), str(r.get("effort")), modelo_de(r.get("agent")))
        celdas.setdefault(k, []).append(r)

    print(f"\n{'fase':<12} {'effort':<8} {'modelo':<10} {'n':>3}  "
          f"{'wall med':>9} {'tokens med':>11}  aviso")
    print("-" * 78)

    flacas = 0
    for (fase, eff, mod), rs in sorted(celdas.items()):
        n = len(rs)
        wall = mediana([float(r["wall_clock_min"]) for r in rs])
        toks = [float(r["subagent_tokens"]) for r in rs
                if isinstance(r.get("subagent_tokens"), (int, float))]
        tk = mediana(toks) if toks else 0.0
        aviso = ""
        if n < N_MINIMO:
            aviso = f"n<{N_MINIMO}: ANECDOTA, no concluir"
            flacas += 1
        print(f"{fase:<12} {eff:<8} {mod:<10} {n:>3}  {wall:>9.1f} {tk:>11,.0f}  {aviso}")

    print(f"\n{flacas} de {len(celdas)} celdas estan por debajo de n={N_MINIMO}.")

    # La comparacion solo tiene sentido cuando la MISMA fase aparece con dos efforts distintos
    por_fase: dict[str, set[str]] = {}
    for (fase, eff, _), _rs in celdas.items():
        por_fase.setdefault(fase, set()).add(eff)
    contrastables = {f: e for f, e in por_fase.items() if len(e) > 1}

    if contrastables:
        print("\nFases con mas de un effort medido (las unicas contrastables):")
        for f, e in sorted(contrastables.items()):
            print(f"  {f}: {sorted(e)}")
        print(
            "\n  Ojo igual: mismo effort no es mismo trabajo. Una fase mas lenta puede serlo\n"
            "  por el effort, por el modelo o porque el trabajo era mas grande. Sin el tamano\n"
            "  de la unidad, el contraste orienta pero no prueba."
        )
    else:
        print(
            "\nNINGUNA fase tiene dos efforts distintos medidos, asi que **no hay ninguna\n"
            "comparacion posible todavia**. La tabla de effort/modelo es una HIPOTESIS.\n"
            "Para que deje de serlo hace falta correr la misma fase con dos efforts."
        )

    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="agregar una fila (effort estampado del entorno)")
    a.add_argument("--change", required=True)
    a.add_argument("--lane", required=True, choices=LANES)
    a.add_argument("--phase", required=True, help="descriptivo, no solo el enum")
    a.add_argument("--agent", required=True, help='"rol (modelo)" — el modelo es obligatorio')
    a.add_argument("--note", default="")
    a.add_argument("--levers", default="", help="lista separada por comas")
    a.add_argument("--duration-ms", type=int, default=None,
                   help="de la notificacion del agente; el wall clock se deriva de aca")
    a.add_argument("--subagent-tokens", type=int, default=None)
    a.add_argument("--tool-uses", type=int, default=None)
    a.add_argument("--no-measurement", action="store_true",
                   help="fila sin numeros; exige --why")
    a.add_argument("--why", default="", help="por que no hay medicion")
    a.add_argument("--effort", default="",
                   help="solo si el entorno no lo expone o si el subagente corrio con otro")
    a.add_argument("--date", default="", help="por defecto hoy")
    a.set_defaults(func=cmd_add)

    c = sub.add_parser("compare", help="agrupa por fase x effort x modelo, con el n a la vista")
    c.set_defaults(func=cmd_compare)

    h = sub.add_parser("health", help="cobertura de los campos que hacen atribuible la comparacion")
    h.add_argument("--strict", action="store_true", help="exit 1 si alguna fila nueva incumple")
    h.add_argument("--tail", type=int, default=40)
    h.set_defaults(func=cmd_health)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
