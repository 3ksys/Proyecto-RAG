"""Unit: el DSN de Postgres se arma con las credenciales percent-encodeadas.

QUE FIJA ESTE ARCHIVO, Y POR QUE ES UN TEST Y NO UN COMENTARIO
--------------------------------------------------------------
El 2026-09-05 `reset:dev-seed` murio contra `dev` con
``ValueError: bad query field`` porque la password del master de RDS trae un
``?`` y el template interpolaba ``${PG_PASSWORD}`` crudo. El arreglo es shell
dentro de un manifiesto de Helm: no lo cubre ningun test de Python, ningun
typecheck y ningun `helm lint` — `helm lint` valida YAML, no la semantica del
`sh -c` de adentro.

O sea que sin este archivo el fix es **una linea que cualquiera puede borrar sin
que nada se ponga rojo**. La segunda mitad (los casos de `dsn.py`) es la red del
camino manual; la primera mitad es la unica prueba que tienen los seis
manifiestos.

LO QUE ESTO NO PRUEBA, dicho en voz alta: que el DSN encodeado CONECTE. Eso
necesita un Postgres real con una password rara y vive en
``tests/integration/test_dsn_special_characters.py``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from mobeats_kb.infrastructure.persistence.postgres.dsn import (
    credentials_encoding_refusal,
    dsn_for_asyncpg,
    unencoded_credential_chars,
)

#: tests/unit/ -> apps/backend -> apps -> raiz del repo.
_REPO_ROOT = Path(__file__).resolve().parents[4]

#: Los seis manifiestos que ARMAN un DSN interpolando usuario y password. La
#: lista se escribe a mano a proposito: un manifiesto nuevo que arme un DSN y no
#: figure aca queda sin cubrir, y el test de abajo `_no_manifest_builds_a_dsn_
#: outside_this_list` es el que convierte ese olvido en rojo.
_MANIFESTS_THAT_BUILD_A_DSN = (
    "charts/mobeats-kb/templates/migration-job.yaml",
    "charts/mobeats-kb/templates/reset-seed-job.yaml",
    "charts/mobeats-kb/templates/reset-wipe-job.yaml",
    "infra/secrets/30-migration-job.yaml",
    "infra/secrets/60-bootstrap-admin.yaml",
    "infra/secrets/61-reset-idp-subject.yaml",
)

#: `postgresql://` o `postgresql+asyncpg://` seguido de una interpolacion de
#: shell como usuario. Captura el nombre de la variable para poder aseverar que
#: es la ENCODEADA y no la cruda.
_DSN_IN_SHELL = re.compile(
    r"postgresql(?:\+asyncpg)?://\$\{(?P<user>\w+)\}:\$\{(?P<password>\w+)\}@"
)

#: El encoding, tal cual esta escrito en los seis. Se exige `safe=""` explicito:
#: sin ese argumento `quote` deja pasar `/` sin encodear, que es exactamente uno
#: de los cuatro caracteres que rompen el parseo.
_QUOTE_CALL = re.compile(
    r"(?P<target>\w+)=\$\(python -c 'import os,urllib\.parse;"
    r"print\(urllib\.parse\.quote\(os\.environ\[\"(?P<source>\w+)\"\], safe=\"\"\)\)'\)"
)


def _read(relative: str) -> str:
    return (_REPO_ROOT / relative).read_text(encoding="utf-8")


@pytest.mark.parametrize("manifest", _MANIFESTS_THAT_BUILD_A_DSN)
def test_manifest_builds_its_dsn_from_percent_encoded_credentials(manifest: str) -> None:
    """El usuario y la password que entran al DSN son los ENCODEADOS.

    Es la asercion que muere si alguien vuelve a poner `${PG_PASSWORD}` crudo —
    la mutacion con la que se verifico este fix.
    """
    body = _read(manifest)

    encoded_targets = {match.group("target") for match in _QUOTE_CALL.finditer(body)}
    assert encoded_targets, (
        f"{manifest} arma un DSN pero no percent-encodea nada. Sin eso, una password "
        "con `?`, `#`, `/` o `@` rompe el parseo o —peor— disca otro host."
    )

    dsn_matches = list(_DSN_IN_SHELL.finditer(body))
    assert dsn_matches, f"{manifest} deberia armar un DSN interpolando usuario y password"

    for match in dsn_matches:
        for role in ("user", "password"):
            variable = match.group(role)
            assert variable in encoded_targets, (
                f"{manifest} interpola `${{{variable}}}` CRUDO en el DSN. Tiene que "
                f'usar la variable que sale de `urllib.parse.quote(..., safe="")`; '
                f"las encodeadas de este archivo son {sorted(encoded_targets)}."
            )


#: Un `set -x` REAL: una linea de shell, no la mencion en un comentario. La
#: version ingenua (`"set -x" not in body`) daba rojo contra el propio comentario
#: que explica por que no hay `set -x` — un test que prohibe documentar la regla.
_SET_X_COMMAND = re.compile(r"^[^\S\n]*set -x\b", re.MULTILINE)

#: El anti-patron: la credencial metida DENTRO del fuente de `python -c` por
#: interpolacion del shell. Ahi la password termina en argv del proceso python.
_QUOTE_OF_A_SHELL_INTERPOLATION = re.compile(r"urllib\.parse\.quote\(\s*[\"']?\$")


@pytest.mark.parametrize("manifest", _MANIFESTS_THAT_BUILD_A_DSN)
def test_manifest_never_puts_the_credential_on_the_command_line(manifest: str) -> None:
    """La password entra al `python -c` por `os.environ`, nunca por argv.

    argv es legible en `ps` y en `/proc/*/cmdline` para cualquier proceso del
    contenedor; el entorno de OTRO proceso no lo es. Y `set -x` escribiria el
    DSN entero en los logs del pod — la misma fuga que este repo ya cerro una
    vez con `redact_dsn`.
    """
    body = _read(manifest)
    assert not _QUOTE_OF_A_SHELL_INTERPOLATION.search(body), (
        f"{manifest} interpola la credencial DENTRO del `python -c`. Asi viaja por "
        "argv y queda legible en `ps` / `/proc/*/cmdline`; tiene que leerse de "
        "`os.environ`."
    )
    assert not _SET_X_COMMAND.search(body), (
        f"{manifest} tiene `set -x`: el DSN lleva la password del master de RDS y "
        "quedaria escrita en los logs del pod."
    )


def test_no_other_manifest_builds_a_dsn_outside_the_covered_list() -> None:
    """Un manifiesto nuevo que arme un DSN tiene que entrar a la lista de arriba.

    Este es el test que atrapa el modo de falla real del fix: no que alguien
    borre el encoding de uno de los seis, sino que aparezca un septimo sitio que
    lo arme crudo y nadie se entere.
    """
    covered = {path.replace("/", "\\") for path in _MANIFESTS_THAT_BUILD_A_DSN} | set(
        _MANIFESTS_THAT_BUILD_A_DSN
    )
    offenders: list[str] = []
    for directory in ("charts/mobeats-kb/templates", "infra/secrets"):
        for candidate in sorted((_REPO_ROOT / directory).glob("*.yaml")):
            relative = candidate.relative_to(_REPO_ROOT).as_posix()
            if relative in covered:
                continue
            if _DSN_IN_SHELL.search(candidate.read_text(encoding="utf-8")):
                offenders.append(relative)
    assert not offenders, (
        "estos manifiestos arman un DSN interpolando shell y no estan en "
        f"_MANIFESTS_THAT_BUILD_A_DSN: {offenders}. Agregarlos (y encodear)."
    )


# --------------------------------------------------------------------------- #
# dsn.py — la red del camino manual
# --------------------------------------------------------------------------- #


def test_dsn_for_asyncpg_strips_only_the_dialect_tag() -> None:
    assert dsn_for_asyncpg("postgresql+asyncpg://u:p@h:5432/d") == "postgresql://u:p@h:5432/d"
    # Idempotente sobre un DSN que ya venia sin el tag.
    assert dsn_for_asyncpg("postgresql://u:p@h:5432/d") == "postgresql://u:p@h:5432/d"


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        # Los cuatro del fallo real, uno por uno y despues juntos.
        ("pa?ss", "?"),
        ("pa#ss", "#"),
        ("pa/ss", "/"),
        ("pa@ss", "@"),
        ("pA?s#s@x/y", "#/?@"),
    ],
)
def test_unencoded_credential_chars_names_every_offending_character(
    password: str, expected: str
) -> None:
    dsn = f"postgresql+asyncpg://mobeats_kb:{password}@dev-host:5432/mobeats_kb"
    assert unencoded_credential_chars(dsn) == expected


@pytest.mark.parametrize(
    ("dsn", "why"),
    [
        ("postgresql+asyncpg://u:p%3Fss%40x@h:5432/d", "ya encodeado: es el caso CORRECTO"),
        ("postgresql+asyncpg://u:plain@h:5432/d", "sin especiales"),
        (
            "postgresql+asyncpg://u:pa:ss@h:5432/d",
            "un `:` en la password es legitimo: el userinfo parte en el PRIMERO",
        ),
        (
            "postgresql+asyncpg://u:p@h:5432/d?sslmode=require",
            "el `?` de la query string esta DESPUES del `@`, no es credencial",
        ),
        ("postgresql+asyncpg://u@h:5432/d", "usuario sin password"),
        ("postgresql+asyncpg://h:5432/d", "sin credenciales"),
        ("no-es-un-dsn", "ni siquiera tiene esquema"),
    ],
)
def test_unencoded_credential_chars_does_not_cry_wolf(dsn: str, why: str) -> None:
    assert unencoded_credential_chars(dsn) == "", why


def test_credentials_encoding_refusal_is_silent_on_a_correct_dsn() -> None:
    assert credentials_encoding_refusal("postgresql+asyncpg://u:p%3Fss@h:5432/d") is None


def test_credentials_encoding_refusal_names_the_characters_but_never_the_password() -> None:
    secret = "sup3rS3cr3t?value"  # noqa: S105 - credencial de test
    message = credentials_encoding_refusal(f"postgresql+asyncpg://u:{secret}@h:5432/d")

    assert message is not None
    # Lo que el operador necesita: QUE caracter, y COMO arreglarlo.
    assert "`?`" in message
    assert "urllib.parse.quote" in message
    assert "DATABASE_URL" in message
    # Y lo que NUNCA debe salir. El traceback que este mensaje reemplaza imprimia
    # el pedazo de password que sigue al `?` — esto es estrictamente menos fuga.
    assert secret not in message
    assert "sup3rS3cr3t" not in message
    assert "value" not in message


def test_credentials_encoding_refusal_uses_the_env_var_it_was_given() -> None:
    message = credentials_encoding_refusal(
        "postgresql+asyncpg://u:pa?ss@h:5432/d", env_var="IDENTITY_DATABASE_URL"
    )
    assert message is not None
    assert message.startswith("ERROR: IDENTITY_DATABASE_URL")


def test_refusal_message_is_ascii_only() -> None:
    """Lo imprime `sys.exit()` por stderr, y el camino manual es una consola Windows.

    Una consola cp1252 muere con `UnicodeEncodeError` sobre un em dash — o sea,
    justo cuando hay que leer el mensaje. Un mensaje de error que no se puede
    imprimir no es un mensaje de error.
    """
    message = credentials_encoding_refusal("postgresql+asyncpg://u:pa?ss@h:5432/d")
    assert message is not None
    message.encode("ascii")
