"""Unit: las guardas del vaciado de `dev` — `infrastructure/ops/reset_dev.py`.

Estas son las funciones PURAS del vaciado: las que deciden si la corrida se
niega, y contra qué. Se testean sin base ni red a propósito — una guarda que
sólo se ejercita cuando hay un Postgres arriba es una guarda que nadie corre.

Lo que NO se prueba acá (vive en `tests/integration/test_reset_dev_wipe.py`,
porque necesita RLS real): que `TRUNCATE` borre filas que `count(*)` no ve.
"""

from __future__ import annotations

import pytest

from mobeats_kb.infrastructure.ops.reset_dev import (
    PRESERVED_TABLES,
    PostgresTarget,
    TableInventory,
    bucket_refusal,
    confirmation_refusal,
    confirmation_token,
    environment_refusal,
    opensearch_refusal,
    postgres_refusal,
    rls_disagreement_note,
    split_postgres_dsn,
)

# --------------------------------------------------------------------------- #
# split_postgres_dsn
# --------------------------------------------------------------------------- #


def test_split_postgres_dsn_extracts_host_and_database_from_the_sqlalchemy_form() -> None:
    target = split_postgres_dsn(
        "postgresql+asyncpg://owner:s3cr3t@mobeats-kb-dev-postgres.rds.amazonaws.com:5432/mobeats_kb"
    )
    assert target == PostgresTarget(
        host="mobeats-kb-dev-postgres.rds.amazonaws.com", database="mobeats_kb"
    )


def test_split_postgres_dsn_accepts_a_password_with_url_encoded_specials() -> None:
    # La password del master de RDS se URL-encodea antes de armar el DSN
    # (migration-job.yaml). Un parser que se rompa con `%40` haría fallar la
    # guarda justo en el entorno real, que es el único donde importa.
    target = split_postgres_dsn("postgresql+asyncpg://owner:p%40ss%2Fword@dev-host:5432/mobeats_kb")
    assert target.host == "dev-host"
    assert target.database == "mobeats_kb"


def test_split_postgres_dsn_rejects_a_url_without_a_database() -> None:
    with pytest.raises(ValueError, match="database"):
        split_postgres_dsn("postgresql+asyncpg://owner:pw@dev-host:5432/")


# --- El parser de la guarda MUST ser el mismo que el de la conexion -------- #
#
# `reset_dev.main` disca con `create_async_engine(args.database_url)`, asi que
# el parser REAL del destino es el de SQLAlchemy.
#
# Con `urlparse`, los tres casos con caracteres especiales daban un destino
# DISTINTO del que se disca. Y el peor no es el que revienta: con `/` en la
# password, `urlparse` no lanzaba nada y devolvia `host='owner'`, o sea que la
# guarda de entorno comparaba un host que no es aquel al que se conecta.
#
# ACTUALIZADO 2026-09-06: `reset-wipe-job.yaml` ya NO interpola `${PG_PASSWORD}`
# crudo — percent-encodea usuario y password igual que `migration-job.yaml`,
# `reset-seed-job.yaml` e `infra/secrets/30-migration-job.yaml`. Estos casos NO
# se retiran por eso: el DSN tambien se arma a mano (port-forward + `export`), y
# el trabajo de esta guarda es ver EXACTAMENTE el destino que el driver va a
# discar, venga bien o mal armado.

_DEV_HOST = "mobeats-kb-dev-postgres.rds.amazonaws.com"


@pytest.mark.parametrize(
    ("password", "why"),
    [
        ("abc123", "control: sin especiales, urlparse tambien acertaba"),
        ("p%40ss%2Fword", "control POSITIVO: ya URL-encodeada, funcionaba antes del cambio"),
        ("ab#c", "urlparse leia el `#` como fragmento: path='' -> ValueError"),
        ("ab?c", "urlparse leia el `?` como query: path='' -> ValueError"),
        ("ab/c", "el PEOR: urlparse NO lanzaba y devolvia host='owner'"),
    ],
)
def test_split_postgres_dsn_reads_the_same_target_the_driver_dials(password: str, why: str) -> None:
    target = split_postgres_dsn(
        f"postgresql+asyncpg://owner:{password}@{_DEV_HOST}:5432/mobeats_kb"
    )
    # Se aseveran los DOS campos a proposito. Aseverar solo que no lanza dejaria
    # pasar el defecto peor, que es el host mal parseado sin excepcion.
    assert target.host == _DEV_HOST, why
    assert target.database == "mobeats_kb", why


def test_split_postgres_dsn_sees_the_same_broken_host_the_driver_would_dial() -> None:
    # Un `@` SIN encodear parte la authority en el lugar equivocado, y eso le
    # pasa igual a SQLAlchemy. El punto no es que la guarda lo arregle —no
    # puede— sino que vea EXACTAMENTE el destino roto que vera el driver, para
    # que `postgres_refusal` se niegue en vez de aprobar otra cosa.
    target = split_postgres_dsn(f"postgresql+asyncpg://owner:ab@c@{_DEV_HOST}:5432/mobeats_kb")
    assert target.host == f"c@{_DEV_HOST}"
    assert target.database == "mobeats_kb"
    refusal = postgres_refusal(
        dialed=target,
        expected=PostgresTarget(host=_DEV_HOST, database="mobeats_kb"),
        server_database="mobeats_kb",
    )
    assert refusal is not None
    assert "HOST INESPERADO" in refusal


def test_split_postgres_dsn_rejects_a_url_without_a_host() -> None:
    with pytest.raises(ValueError, match="host"):
        split_postgres_dsn("postgresql+asyncpg:///mobeats_kb")


# --------------------------------------------------------------------------- #
# environment_refusal — capa 2 del guard de entorno
# --------------------------------------------------------------------------- #


def test_environment_refusal_allows_exactly_dev() -> None:
    assert environment_refusal("dev") is None


@pytest.mark.parametrize("environment", ["prod", "aws", "staging", "local", ""])
def test_environment_refusal_blocks_every_other_environment(environment: str) -> None:
    refusal = environment_refusal(environment)
    assert refusal is not None
    assert repr(environment) in refusal


def test_environment_refusal_is_case_sensitive_and_fails_closed() -> None:
    # `DEV` NO se normaliza a `dev`. Aceptar variantes convierte la guarda en
    # una adivinanza: lo que se compara es el valor literal de `global.env`, y
    # ese valor es `dev` exacto en values-dev.yaml.
    assert environment_refusal("DEV") is not None


def test_environment_refusal_does_not_accept_a_padded_value() -> None:
    assert environment_refusal(" dev ") is not None


# --------------------------------------------------------------------------- #
# postgres_refusal — contra qué base estamos parados, en DOS hechos
# --------------------------------------------------------------------------- #

_EXPECTED = PostgresTarget(host="mobeats-kb-dev-postgres.rds.amazonaws.com", database="mobeats_kb")


def test_postgres_refusal_passes_when_dialed_host_and_server_database_both_match() -> None:
    assert (
        postgres_refusal(dialed=_EXPECTED, expected=_EXPECTED, server_database="mobeats_kb") is None
    )


def test_postgres_refusal_blocks_a_dsn_pointed_at_another_host() -> None:
    dialed = PostgresTarget(
        host="mobeats-kb-prod-postgres.rds.amazonaws.com", database="mobeats_kb"
    )
    refusal = postgres_refusal(dialed=dialed, expected=_EXPECTED, server_database="mobeats_kb")
    assert refusal is not None
    assert "mobeats-kb-prod-postgres.rds.amazonaws.com" in refusal
    assert _EXPECTED.host in refusal


def test_postgres_refusal_blocks_when_the_server_reports_another_database() -> None:
    # Este es el hecho NO circular: lo dice el servidor (`current_database()`),
    # no el DSN que nosotros mismos armamos.
    refusal = postgres_refusal(dialed=_EXPECTED, expected=_EXPECTED, server_database="postgres")
    assert refusal is not None
    assert "current_database" in refusal
    assert "'postgres'" in refusal


def test_postgres_refusal_blocks_when_the_dsn_database_disagrees_with_the_expected_one() -> None:
    dialed = PostgresTarget(host=_EXPECTED.host, database="otra_base")
    refusal = postgres_refusal(dialed=dialed, expected=_EXPECTED, server_database="mobeats_kb")
    assert refusal is not None
    assert "otra_base" in refusal


# --------------------------------------------------------------------------- #
# opensearch_refusal / bucket_refusal
# --------------------------------------------------------------------------- #


def test_opensearch_refusal_passes_when_the_url_host_matches_the_expected_domain() -> None:
    assert (
        opensearch_refusal(
            url="https://vpc-mobeats-kb-dev-abc.us-east-1.es.amazonaws.com:443",
            expected_host="vpc-mobeats-kb-dev-abc.us-east-1.es.amazonaws.com",
        )
        is None
    )


def test_opensearch_refusal_blocks_another_domain() -> None:
    refusal = opensearch_refusal(
        url="https://vpc-mobeats-kb-prod-xyz.us-east-1.es.amazonaws.com:443",
        expected_host="vpc-mobeats-kb-dev-abc.us-east-1.es.amazonaws.com",
    )
    assert refusal is not None
    assert "prod" in refusal


def test_bucket_refusal_passes_on_an_exact_match_and_blocks_anything_else() -> None:
    assert bucket_refusal(bucket="mobeats-kb-dev-raw", expected_bucket="mobeats-kb-dev-raw") is None
    refusal = bucket_refusal(bucket="mobeats-kb-prod-raw", expected_bucket="mobeats-kb-dev-raw")
    assert refusal is not None
    assert "mobeats-kb-prod-raw" in refusal


# --------------------------------------------------------------------------- #
# confirmation — la destrucción que alguien tiene que tipear
# --------------------------------------------------------------------------- #


def test_confirmation_token_names_the_target_so_one_environments_token_cannot_authorize_another() -> (
    None
):
    dev = confirmation_token(database="mobeats_kb", host="mobeats-kb-dev-postgres.rds.aws")
    other = confirmation_token(database="mobeats_kb", host="mobeats-kb-prod-postgres.rds.aws")
    assert dev != other
    assert "mobeats-kb-dev-postgres.rds.aws" in dev


def test_confirmation_refusal_blocks_a_missing_confirmation() -> None:
    # Correr el job SIN la variable es el modo inventario: imprime y no toca
    # nada. Por eso la ausencia se niega igual que un valor equivocado.
    refusal = confirmation_refusal(provided=None, expected="WIPE mobeats_kb@dev-host")
    assert refusal is not None
    assert "WIPE mobeats_kb@dev-host" in refusal


def test_confirmation_refusal_blocks_a_token_typed_for_another_target() -> None:
    refusal = confirmation_refusal(
        provided="WIPE mobeats_kb@prod-host", expected="WIPE mobeats_kb@dev-host"
    )
    assert refusal is not None


def test_confirmation_refusal_accepts_the_exact_token() -> None:
    assert (
        confirmation_refusal(
            provided="WIPE mobeats_kb@dev-host", expected="WIPE mobeats_kb@dev-host"
        )
        is None
    )


def test_confirmation_refusal_tolerates_surrounding_whitespace() -> None:
    # Las variables de un job manual de GitLab se pegan a mano y arrastran
    # espacios/newline. Un espacio invisible no es una decisión distinta.
    assert (
        confirmation_refusal(
            provided="  WIPE mobeats_kb@dev-host\n", expected="WIPE mobeats_kb@dev-host"
        )
        is None
    )


def test_confirmation_refusal_is_case_sensitive() -> None:
    assert (
        confirmation_refusal(
            provided="wipe mobeats_kb@dev-host", expected="WIPE mobeats_kb@dev-host"
        )
        is not None
    )


# --------------------------------------------------------------------------- #
# rls_disagreement_note — cómo se esquiva el `0` de la RLS
# --------------------------------------------------------------------------- #


def test_rls_disagreement_note_is_silent_when_both_readings_agree() -> None:
    inventory = [
        TableInventory(table="sources", estimated_rows=3, visible_rows=3),
        TableInventory(table="chunks", estimated_rows=0, visible_rows=0),
    ]
    assert rls_disagreement_note(inventory) is None


def test_rls_disagreement_note_fires_when_count_star_reads_zero_over_an_estimated_nonzero() -> None:
    # ESTE es el caso de `dev`: el master de RDS es `rds_superuser`, NO
    # superusuario, así que `FORCE ROW LEVEL SECURITY` lo filtra y `count(*)`
    # devuelve 0 sobre una tabla con filas. El desacuerdo entre las dos
    # lecturas ES la señal, y se dice en voz alta en vez de reportar "vacía".
    inventory = [
        TableInventory(table="sources", estimated_rows=42, visible_rows=0),
        TableInventory(table="chunks", estimated_rows=0, visible_rows=0),
    ]
    note = rls_disagreement_note(inventory)
    assert note is not None
    assert "sources" in note
    assert "chunks" not in note


def test_every_refusal_message_is_pure_ascii() -> None:
    """Un guion largo en un mensaje operativo se lee como mojibake en cp1252.

    Es la misma regla que ya tiene `bootstrap_admin.py`, y por la misma razon:
    la consola de Windows arranca en cp1252 y no puede decodificar los bytes
    UTF-8. Que el mensaje ilegible sea justamente el que explica como autorizar
    un borrado irreversible es el peor lugar posible para que pase.
    """
    messages = [
        environment_refusal("prod"),
        postgres_refusal(
            dialed=PostgresTarget(host="otro", database="mobeats_kb"),
            expected=_EXPECTED,
            server_database="mobeats_kb",
        ),
        opensearch_refusal(url="https://otro:443", expected_host="esperado"),
        bucket_refusal(bucket="otro", expected_bucket="esperado"),
        confirmation_refusal(provided=None, expected="WIPE db@host"),
        rls_disagreement_note([TableInventory(table="orgs", estimated_rows=1, visible_rows=0)]),
    ]
    for message in messages:
        assert message is not None
        assert message.isascii(), f"mensaje con bytes no-ASCII: {message!r}"


def test_alembic_version_is_preserved_by_name() -> None:
    # Truncar `alembic_version` haría que la migración siguiente reaplicara
    # toda la historia sobre un esquema que ya está en head.
    assert "alembic_version" in PRESERVED_TABLES
