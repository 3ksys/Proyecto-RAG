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
)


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

    h = sub.add_parser("health", help="cobertura de los campos que hacen atribuible la comparacion")
    h.add_argument("--strict", action="store_true", help="exit 1 si alguna fila nueva incumple")
    h.add_argument("--tail", type=int, default=40)
    h.set_defaults(func=cmd_health)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
