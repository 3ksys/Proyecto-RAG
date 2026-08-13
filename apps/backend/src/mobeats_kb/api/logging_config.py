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

    Invocarla más de una vez en el mismo proceso NO agrega un segundo handler
    ni duplica líneas — el guard `_LOG_CONFIGURED` + `_LOCK` espeja el patrón
    de idempotencia de `configure_otel` (`api/telemetry.py:42-43`).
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
