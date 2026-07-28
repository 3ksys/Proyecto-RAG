#!/usr/bin/env python3
"""Valida el CONTRATO de GitLab CI en los .yml del pipeline, antes de pushear.

POR QUÉ ESTO NO PUEDE SER UN JOB DE CI
--------------------------------------
Cuando un archivo de pipeline es inválido, GitLab NO corre ningún job: falla con
"Unable to run pipeline" y 0 jobs. Un job de CI que valide el YAML nunca llegaría
a ejecutarse, así que el chequeo tiene que correr LOCAL, antes del push.

QUÉ CHEQUEA, Y POR QUÉ ESO
--------------------------
`yaml.safe_load` NO alcanza: un archivo roto puede ser YAML perfectamente válido.
El caso real que motivó este script:

    - echo "===== OPENSEARCH (la JVM tarda: hasta 90s) ====="

Ese ": " (dos puntos + espacio) dentro de un escalar sin quotes hace que YAML lo
parsee como MAPPING, no como string. El archivo carga sin error, pero GitLab
rechaza el pipeline entero con:

    jobs:probe:services:script config should be a string or a nested array
    of strings up to 10 levels deep

...y deja la branch sin CI hasta que se arregle. De ahí que lo que se valida sea
el TIPO de cada item, no que el archivo parsee.

Uso:
    python scripts/validate-ci-yaml.py        # o: task ci:validate
Sale 1 si encuentra algo que GitLab rechazaría.
"""

from __future__ import annotations

import pathlib
import sys
from typing import Any

import yaml

#: Claves cuyos items GitLab exige que sean strings (o arrays anidados de strings).
SCRIPT_KEYS = ("script", "before_script", "after_script")

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _check_items(where: str, items: Any, problems: list[tuple[str, str, str]]) -> None:
    """Recorre una lista de comandos, permitiendo anidamiento, y junta los no-string."""
    if not isinstance(items, list):
        problems.append((where, type(items).__name__, f"{items!r}"[:120]))
        return
    for index, item in enumerate(items):
        if isinstance(item, list):
            _check_items(f"{where}[{index}]", item, problems)
        elif not isinstance(item, str):
            problems.append((f"{where}[{index}]", type(item).__name__, f"{item!r}"[:120]))


def _pipeline_files() -> list[pathlib.Path]:
    root = REPO_ROOT / ".gitlab-ci.yml"
    included = sorted((REPO_ROOT / ".gitlab" / "ci").glob("*.yml"))
    return [p for p in [root, *included] if p.exists()]


def main() -> int:
    problems: list[tuple[str, str, str]] = []
    files = _pipeline_files()
    if not files:
        print("No se encontraron archivos de pipeline; nada que validar.")
        return 0

    for path in files:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            print(f"{path.name}: YAML INVÁLIDO -> {exc}")
            return 1
        if not isinstance(data, dict):
            print(f"{path.name}: el top-level no es un mapping")
            return 1

        for job, config in data.items():
            if not isinstance(config, dict):
                continue  # `stages`, `variables`, etc.
            for key in SCRIPT_KEYS:
                if key in config:
                    _check_items(f"{path.name}::{job}:{key}", config[key], problems)
        print(f"{path.name}: OK")

    if problems:
        print("\nGitLab va a RECHAZAR el pipeline por estos items:")
        for where, kind, value in problems:
            print(f"  {where}: es {kind}, no str -> {value}")
        print(
            "\nCausa casi siempre la misma: un ': ' dentro de un comando sin quotes. "
            "Encerrá la línea en comillas simples."
        )
        return 1

    print(f"\nOK: todos los items de script son strings en {len(files)} archivo(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
