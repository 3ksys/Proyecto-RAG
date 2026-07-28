"""Espera acotada a que un servicio externo acepte conexiones.

POR QUÉ EXISTE
--------------
El runner de CI corre con ``network_mode = "host"``, así que el health check propio
de GitLab NO funciona: falla con "host type networking can't be used with links" y
marca todos los services como "probably didn't start properly" aunque hayan
arrancado bien (confirmado en el pipeline #7640, donde los cuatro respondieron por
localhost en ~1-2s).

Consecuencia directa: **GitLab no garantiza que un service esté listo** cuando
arranca el script del job. La única garantía es que cada fixture espere por su
cuenta. Postgres y OpenSearch ya lo hacían con sus propios loops; este helper es
para que Valkey y MinIO —que conectaban de inmediato— dejen de correr una carrera.

En la práctica los services arrancan durante la preparación del job (pull de
imágenes, git fetch, ``uv sync``), así que suelen estar listos antes de la primera
consulta. "Suelen" no alcanza: es la clase de flakiness que este trabajo vino a
eliminar.

EL PRESUPUESTO ES TIEMPO, NO INTENTOS
-------------------------------------
Medido contra un endpoint caído: una sonda de boto3 tarda ~5s por intento (hay
overhead fijo de botocore además del ``connect_timeout``), mientras que un ping a
Valkey sobre un puerto cerrado vuelve en microsegundos. Con un presupuesto en
"intentos", el mismo número da 30s para uno y 2.5 MINUTOS para el otro, y el job
queda colgado en vez de fallar rápido. Un deadline en segundos es la única unidad
que se comporta igual para ambos.
"""

from __future__ import annotations

import time
from collections.abc import Callable

#: Presupuesto por defecto. Generoso para un arranque lento (la JVM de OpenSearch
#: con 2 vCPU), pero acotado para que un servicio caído no cuelgue el job.
DEFAULT_TIMEOUT = 60.0


def wait_until_ready(
    probe: Callable[[], object],
    *,
    what: str,
    timeout: float = DEFAULT_TIMEOUT,
    delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Llama a ``probe`` hasta que no falle, o hasta agotar ``timeout`` segundos.

    Args:
        probe: callable sin argumentos. Se considera "listo" si devuelve algo truthy
            o ``None`` (para que sirva un ``lambda: client.ping()`` que no devuelve
            nada útil). Si levanta excepción cuenta como "todavía no": mientras un
            servicio arranca, conectar TIRA error, y eso es información esperada.
        what: qué se está esperando, para el mensaje de error.
        timeout: presupuesto en segundos. El deadline se evalúa ENTRE consultas, así
            que el tiempo real hasta rendirse es ``timeout`` más, como máximo, lo que
            tarde la sonda en vuelo (no se la puede abortar a mitad de camino). Con
            la sonda de boto3 (~5s) eso midió 67.9s para un presupuesto de 60s.
            Siempre se hace al menos una consulta, incluso con ``timeout=0``.
        delay: segundos entre consultas.
        sleep / monotonic: inyectables para testear sin dormir de verdad.

    Raises:
        RuntimeError: si se agota el presupuesto. Incluye el último error real —
            sin la causa, un timeout de readiness es indebuggeable.
    """
    deadline = monotonic() + timeout
    last_error: Exception | None = None

    while True:
        try:
            result = probe()
            if result is None or result:
                return
            last_error = None
        except Exception as exc:  # noqa: BLE001 - reintento acotado sobre el arranque
            last_error = exc

        # Sin tiempo para otra consulta después de esperar → rendirse ahora, en vez
        # de dormir al vacío y pasarse del deadline.
        if monotonic() + delay >= deadline:
            break
        sleep(delay)

    cause = f" Último error: {last_error}" if last_error is not None else ""
    raise RuntimeError(f"{what} no quedó listo en {timeout:g}s.{cause}")
