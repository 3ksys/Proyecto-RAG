"""Bootstrap de logging estándar de Python para el proceso (Fase 1, logging-bootstrap).

Módulo responsable de configurar un `StreamHandler` sobre el logger ROOT — no
sobre `mobeats_kb` específicamente — porque la causa raíz de que hoy no se vea
ningún `INFO` de `mobeats_kb.*` no es el nivel de esos loggers, sino que no hay
handler en NINGUNA parte de la cadena de ancestros: los records caen en
`logging.lastResort`, que solo emite WARNING y superior.

Separado de `api/telemetry.py` (que importa el SDK de OTel a nivel de módulo)
para que el logging pueda configurarse sin arrastrar ese costo — design D3.

Coexistencia con `arq` y `uvicorn` (design D3): ambos configuran sus propios
loggers (namespaces `arq`, `uvicorn`/`uvicorn.*`) vía `logging.config.dictConfig`
con `disable_existing_loggers: False`, y declaran handlers SOLO sobre sus propios
namespaces — nunca sobre root (`arq/logs.py:12-20`, `uvicorn/config.py:69-100`).
Consecuencia en ambas direcciones:
  - Ellos no nos pisan: `disable_existing_loggers: False` deja nuestro handler
    de root intacto sin importar si su `dictConfig` corre antes o después.
  - Nosotros no los pisamos: `configure_logging` NUNCA llama `dictConfig` —
    solo `logging.getLogger().addHandler(...)` — así que sus handlers de
    namespace quedan intactos.

EFECTO COLATERAL ACEPTADO, NO UNA REGRESIÓN: ni `arq` (`arq/logs.py:12-20`) ni
`uvicorn` (`uvicorn/config.py:69-100`) setean `propagate=False` en sus loggers,
así que una vez que root tiene handler, sus records SUBEN a root y se emiten
DOS VECES — una vez por su propio handler de namespace, una vez por el handler
de root que agrega esta función. Es visible en el arranque de uvicorn y en las
líneas de job de arq. Se acepta como costo del fix mínimo (design D3); si
molesta operativamente, `propagate=False` en esos dos loggers es un cambio
propio, fuera de alcance de este cambio. NO reportar como bug.
"""

from __future__ import annotations

import logging
import sys
import threading

_LOG_CONFIGURED: bool = False
_LOCK = threading.Lock()

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str | None = None) -> None:
    """Configura el logger ROOT con un `StreamHandler` a stdout. Idempotente.

    Args:
        level: nombre de nivel (`"INFO"`, `"WARNING"`, ...). `None` → `"INFO"`.

    La auditoría del rol de administrador (`admin_role_changed`, logger
    `mobeats_kb.audit`) se emite en INFO: con `level` en WARNING o más se pierde
    sin aviso. Ver `docs/setup/auth-access.md` §5.

    Invocarla más de una vez en el mismo proceso NO agrega un segundo handler
    ni duplica líneas — el guard `_LOG_CONFIGURED` + `_LOCK` espeja el patrón
    de idempotencia de `configure_otel` (`_CONFIGURED` + `_LOCK` en `api/telemetry.py`).
    """
    global _LOG_CONFIGURED

    resolved_level = level or "INFO"

    with _LOCK:
        if _LOG_CONFIGURED:
            return

        root = logging.getLogger()
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        root.addHandler(handler)
        root.setLevel(resolved_level)

        _LOG_CONFIGURED = True


def _reset_log_configured_for_tests() -> None:
    """Resetea el flag de idempotencia `_LOG_CONFIGURED` para uso EXCLUSIVO en tests.

    Sin este helper, el segundo gate del mismo proceso de test correría contra
    `_LOG_CONFIGURED=True` (ya seteado por un test anterior) y `configure_logging`
    haría un no-op silencioso — el modo de falla exacto que el gate de regresión
    I-LOG-1 existe para prevenir. NO invocar desde código de producción.
    """
    global _LOG_CONFIGURED
    _LOG_CONFIGURED = False


def redact_dsn(dsn: str | None) -> str | None:
    """Devuelve ``dsn`` con la contraseña reemplazada por ``***``.

    POR QUÉ ESTO VIVE ACÁ. Observado en AWS dev el 2026-08-13, en el primer
    arranque del worker DESPUÉS de que I-LOG-1 hiciera que los records ``INFO``
    se emitieran de verdad::

        INFO mobeats_kb.worker arq worker startup —
        redis_url=rediss://:<PASSWORD REAL>@master.mobeats-kb-dev-valkey...

    La línea que filtra (``worker_settings.py``) es ANTERIOR a este cambio, pero
    estaba **inerte** mientras todo ``INFO`` de ``mobeats_kb.*`` se descartaba.
    Arreglar el logging convirtió una línea dormida en una fuga de credenciales
    en cada arranque — así que es consecuencia de este cambio y le toca cerrarla.

    QUÉ CONSERVA Y POR QUÉ. Esquema, usuario, host, puerto y path sobreviven: sin
    ellos el log no dice nada y una redacción que devuelve una constante es
    trivialmente "segura" e inútil. El usuario es diagnóstico (qué rol conectó);
    la contraseña no lo es nunca.

    Nunca levanta: se invoca en el arranque, y no puede ser el motivo por el que
    un worker no bootea. Un valor sin credenciales pasa intacto.
    """
    if not dsn:
        return dsn
    # Sólo el netloc puede llevar credenciales, y sólo antes del último `@`
    # (una contraseña puede contener `@` codificado, el host no).
    scheme, sep, rest = dsn.partition("://")
    if not sep or "@" not in rest:
        return dsn
    userinfo, _, hostpart = rest.rpartition("@")
    if ":" not in userinfo:
        # `usuario@host` sin contraseña — nada que ocultar.
        return dsn
    user, _, _password = userinfo.partition(":")
    return f"{scheme}://{user}:***@{hostpart}"
