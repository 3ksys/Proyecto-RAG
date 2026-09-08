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

EL SEGUNDO CHEQUEO NO ES DE YAML
--------------------------------
Cada job que habla con el cluster pinea su kubectl con `K8S_MINOR`, y ese valor
tiene que seguir a `kubernetes_version` de `infra/terraform/envs/dev.tfvars`.
GitLab NO rechaza un desalineado -- el pipeline corre verde -- y por eso hace
falta chequearlo acá: el upgrade a 1.35 dejó seis jobs en 1.34 y no rompió nada,
porque la skew de K8s tolera un minor. Rompe el upgrade SIGUIENTE, en deploy:dev.

Ese contrato YA estaba escrito como comentario en addons.yml ("Al subir el
cluster de versión, bumpear acá") y el commit del upgrade igual lo incumplió.
Un comentario que le da una instrucción al futuro no es un gate; esto sí.

Uso:
    python scripts/validate-ci-yaml.py        # o: task ci:validate
Sale 1 si encuentra algo que GitLab rechazaría, o si el kubectl de CI no sigue
al cluster.
"""

from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import yaml

#: Claves cuyos items GitLab exige que sean strings (o arrays anidados de strings).
SCRIPT_KEYS = ("script", "before_script", "after_script")

#: Las `variables:` de un JOB las exporta el runner con bash, así que el nombre
#: tiene que ser un identificador válido. Las de un SERVICE las consume Docker
#: directamente (sin export), así que ahí un punto es legal — es la diferencia que
#: hizo fallar probe:services con:
#:     export: `discovery.type=single-node': not a valid identifier
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Fuente de verdad de la version del cluster. `K8S_MINOR` en los jobs pinea el
#: kubectl que se descarga, y tiene que seguir a esta.
DEV_TFVARS = REPO_ROOT / "infra" / "terraform" / "envs" / "dev.tfvars"

#: `kubernetes_version = "1.35"`, tolerando espacios alrededor del `=`.
KUBERNETES_VERSION = re.compile(r'^\s*kubernetes_version\s*=\s*"([^"]+)"', re.MULTILINE)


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


def _cluster_minor() -> str | None:
    """Devuelve el `kubernetes_version` de dev.tfvars, o None si no se puede leer.

    None NO se trata como "nada que chequear": el caller lo reporta como
    problema. Un chequeo que se saltea solo cuando no encuentra su fuente de
    verdad es exactamente el defecto que este gate existe para cerrar.
    """
    try:
        texto = DEV_TFVARS.read_text(encoding="utf-8")
    except OSError:
        return None
    hallado = KUBERNETES_VERSION.search(texto)
    return hallado.group(1) if hallado else None


def _pipeline_files() -> list[pathlib.Path]:
    root = REPO_ROOT / ".gitlab-ci.yml"
    included = sorted((REPO_ROOT / ".gitlab" / "ci").glob("*.yml"))
    return [p for p in [root, *included] if p.exists()]


def main() -> int:
    problems: list[tuple[str, str, str]] = []
    desalineados: list[tuple[str, str]] = []
    minor = _cluster_minor()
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
            declarado = (config.get("variables") or {}).get("K8S_MINOR")
            if declarado is not None and str(declarado) != minor:
                desalineados.append((f"{path.name}::{job}", str(declarado)))
            for name in config.get("variables") or {}:
                if not IDENTIFIER.fullmatch(str(name)):
                    problems.append(
                        (
                            f"{path.name}::{job}:variables",
                            "nombre no exportable por bash",
                            f"{name!r} — moverlo a variables del service si es para un service",
                        )
                    )
        print(f"{path.name}: OK")

    if minor is None:
        print(
            f"\nNo se pudo leer `kubernetes_version` de {DEV_TFVARS}.\n"
            "Ese archivo es la fuente de verdad de la version del cluster; sin él no se\n"
            "puede validar el pin de kubectl. Si se movió, actualizar DEV_TFVARS acá."
        )
        return 1

    if desalineados:
        print(f"\nEl kubectl de CI NO sigue al cluster (dev.tfvars dice {minor}):")
        for donde, valor in desalineados:
            print(f"  {donde}: K8S_MINOR = {valor!r}")
        print(
            "\nHoy puede no romper: la skew policy de K8s tolera ±1 minor. Lo que rompe\n"
            "es el upgrade SIGUIENTE, que deja dos de diferencia — y rompe en deploy:dev,\n"
            f"no en apply. Bumpear los K8S_MINOR a {minor} en TODOS los jobs."
        )
        return 1

    if problems:
        print("\nEl pipeline va a FALLAR por esto:")
        for where, kind, value in problems:
            print(f"  {where}: {kind} -> {value}")
        # El hint solo si aplica: mezclar las dos causas desorienta a quien lo lee.
        if any(":variables" not in where for where, _, _ in problems):
            print(
                "\nEn los script, la causa casi siempre es un ': ' dentro de un comando "
                "sin quotes (YAML lo vuelve un mapping). Encerrá la línea en comillas simples."
            )
        return 1

    print(f"\nOK: todos los items de script son strings en {len(files)} archivo(s).")
    print(f"OK: el K8S_MINOR de cada job sigue al cluster ({minor}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
