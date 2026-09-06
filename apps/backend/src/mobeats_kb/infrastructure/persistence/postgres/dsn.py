"""El DSN de Postgres: por que se percent-encodea, y que hacer si no se hizo.

POR QUE EXISTE ESTE MODULO
--------------------------
El 2026-09-05 el job `reset:dev-seed` murio contra `dev` asi::

    File "asyncpg/connect_utils.py", line 293, in _parse_connect_dsn_and_args
        query = urllib.parse.parse_qs(parsed.query, strict_parsing=True)
    ValueError: bad query field: 'Ij2S@mobeats-kb-dev-postgres...:5432/mobeats_kb'

La password del master de RDS trae un ``?`` sin encodear. ``asyncpg`` parsea el
DSN con ``urllib.parse``, asi que todo lo que sigue al ``?`` se lee como query
string. Y no es un accidente que se arregle una vez: el RDS de dev usa
``manage_master_user_password = true`` (``infra/terraform/modules/data/rds.tf``),
o sea que AWS **rota** esa password sola. La proxima puede traer otro caracter.

LA PREVENCION VIVE EN QUIEN ARMA EL DSN, NO ACA
------------------------------------------------
Percent-encodear usuario y password ANTES de interpolarlos es lo unico que
cierra el problema, y eso pasa en el shell de los Jobs:
``charts/mobeats-kb/templates/{migration,reset-seed,reset-wipe}-job.yaml`` e
``infra/secrets/{30-migration-job,60-bootstrap-admin,61-reset-idp-subject}.yaml``.

Este modulo es la RED para el DSN que arma **una persona a mano** —
``bootstrap_admin.py`` / ``seed_tenant.py`` / ``seed_access_matrix.py`` con un
port-forward y un ``export DATABASE_URL=...`` en su terminal—, que es el unico
camino que ningun template cubre.

POR QUE DIAGNOSTICA Y NO REPARA
-------------------------------
Un DSN ya encodeado y uno sin encodear son **indistinguibles**: ``%3F`` puede
ser un ``?`` encodeado, o un ``%``, un ``3`` y una ``F`` literales. Encodear aca
convertiria un DSN correcto en ``%253F`` y romperia la conexion que funcionaba.
Se detecta y se explica; encodear es de quien ARMA el DSN.

LO QUE ESTA DETECCION NO PUEDE VER, dicho en voz alta
-----------------------------------------------------
Un ``%`` literal en la password. Medido: ``postgresql+asyncpg://u:pa%41ss@h/d``
parsea **sin ningun error** y devuelve la password ``paAss`` — el parser decodifico
``%41`` a ``A``. No hay señal posible: el DSN es sintacticamente valido y la unica
consecuencia es un ``InvalidPasswordError`` que parece una password equivocada.
Por eso el fix primario es encodear en el origen y esto es una red, no un sustituto.

LOS CUATRO CARACTERES, MEDIDOS (2026-09-06, `pgvector/pgvector:pg16` real)
--------------------------------------------------------------------------
Contenedor con password ``pA?s#s@x/y``; el DSN encodeado conecta y el crudo no.

===========  =====================================  ==========================
caracter     ``asyncpg.connect`` (los 3 scripts)    ``make_url`` (SQLAlchemy)
===========  =====================================  ==========================
``?``        ValueError: bad query field            parsea BIEN
``#``        ValueError: invalid literal for int()  parsea BIEN
``/``        ValueError: invalid literal for int()  parsea BIEN
``@``        gaierror: getaddrinfo failed           host=``ss@127.0.0.1`` MAL
===========  =====================================  ==========================

Dos consecuencias que fijaron el diseño de abajo:

1. **El ``@`` es el peor, y por eso la guarda corre ANTES de conectar en vez de
   ser un ``except``.** ``socket.gaierror`` es subclase de ``OSError``, asi que
   los tres scripts YA lo atrapaban y contestaban *"¿Levantaste el
   port-forward?"* — mandando a mirar la red en vez de la password.
2. **SQLAlchemy no "tolera": tolera TRES de los cuatro.** Con un ``@`` crudo no
   lanza nada y disca otro host. Un Job que arma el DSN crudo y se lo pasa a
   SQLAlchemy no esta bien: esta esperando la rotacion equivocada.
"""

from __future__ import annotations

#: El prefijo con el tag de dialecto que usa SQLAlchemy y que asyncpg no acepta.
ASYNCPG_DIALECT_SCHEME = "postgresql+asyncpg://"
_PLAIN_SCHEME = "postgresql://"

#: Caracteres que, crudos en usuario o password, cambian DONDE termina cada campo
#: del DSN (tabla del docstring). NO incluye ``:``: el parseo del userinfo parte
#: en el PRIMER ``:``, asi que un ``:`` en la password es legitimo y flaggearlo
#: seria un falso positivo sobre passwords que hoy funcionan.
CHARS_THAT_MUST_BE_ENCODED = "#/?@"

#: El patron a copiar, identico en los seis manifiestos que arman un DSN. La
#: credencial viaja por ``os.environ`` y NO por argv a proposito: argv es visible
#: en ``ps`` / ``/proc/*/cmdline`` para cualquier proceso del contenedor.
HOW_TO_ENCODE = (
    "  Como armarlo bien (el mismo patron que usan los Jobs del chart):\n"
    "\n"
    "      export PG_USER='...' PG_PASSWORD='...'\n"
    "      ENC_USER=$(python -c 'import os,urllib.parse;"
    'print(urllib.parse.quote(os.environ["PG_USER"], safe=""))\')\n'
    "      ENC_PASS=$(python -c 'import os,urllib.parse;"
    'print(urllib.parse.quote(os.environ["PG_PASSWORD"], safe=""))\')\n'
    '      export DATABASE_URL="postgresql+asyncpg://${ENC_USER}:${ENC_PASS}@<host>:<port>/<db>"\n'
    "\n"
    "  NO se encodea solo a proposito: un DSN ya encodeado y uno sin encodear se\n"
    "  ven igual, asi que 'arreglarlo' aca convertiria un `%3F` legitimo en `%253F`."
)


def dsn_for_asyncpg(url: str) -> str:
    """asyncpg quiere ``postgresql://`` — sin el tag de dialecto de SQLAlchemy."""
    return url.replace(ASYNCPG_DIALECT_SCHEME, _PLAIN_SCHEME, 1)


def unencoded_credential_chars(dsn: str) -> str:
    """Los caracteres crudos del usuario/password que rompen el parseo, ordenados.

    Devuelve ``""`` cuando el DSN esta bien formado (o cuando no trae
    credenciales, que tampoco es problema de esta funcion).

    EL CORTE ES EL ULTIMO ``@``, y eso tiene un falso positivo conocido: un
    ``@`` dentro del nombre de la base o de un parametro de query correria el
    corte y flaggearia caracteres que estan del lado del host. Ninguna de las
    dos formas existe en este repo, y el costo de equivocarse es un mensaje
    accionable de mas, no una conexion equivocada. Cortar por el PRIMER ``@`` en
    cambio no podria ver el caso que mas duele, que es justamente un ``@`` crudo
    dentro de la password.
    """
    _, separator, rest = dsn.partition("://")
    if not separator or "@" not in rest:
        return ""
    userinfo = rest[: rest.rindex("@")]
    return "".join(sorted({char for char in userinfo if char in CHARS_THAT_MUST_BE_ENCODED}))


def credentials_encoding_refusal(dsn: str, *, env_var: str = "DATABASE_URL") -> str | None:
    """Mensaje accionable si el DSN trae credenciales sin encodear; si no, ``None``.

    Nombra los caracteres ofensores pero NUNCA la password ni su posicion. Es
    estrictamente menos filtracion que el estado actual: el traceback de
    ``parse_qs`` imprime el pedazo de password que sigue al ``?``.
    """
    offenders = unencoded_credential_chars(dsn)
    if not offenders:
        return None
    listed = " ".join(f"`{char}`" for char in offenders)
    return (
        f"ERROR: {env_var} trae {listed} sin percent-encodear en el usuario o la password.\n"
        "\n"
        "  El parser del DSN los lee como SEPARADORES, no como parte de la credencial:\n"
        "  `?` abre la query string, `#` el fragmento, `/` el path y `@` corta el host.\n"
        "  Segun cual sea, la conexion revienta con un error que no nombra la password\n"
        # ASCII puro en el mensaje: lo imprime `sys.exit()` por stderr, y una consola
        # cp1252 (Windows, el camino manual de este mensaje) muere con UnicodeEncodeError
        # justo cuando se lo necesita leer.
        "  (`bad query field`) o -peor- disca OTRO host sin avisar (`getaddrinfo failed`).\n"
        "\n"
        f"{HOW_TO_ENCODE}\n"
    )
