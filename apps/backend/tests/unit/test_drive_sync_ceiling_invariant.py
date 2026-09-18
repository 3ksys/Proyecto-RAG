"""Unit: la INVARIANTE de D16 entre el techo de cola y la ventana del janitor.

Este test NO fija el valor correcto de `DRIVE_SYNC_MAX_IN_FLIGHT`. El default
**20 sigue sin medición**: la tarea 4.6 cerró SIN medirlo, porque el número que
hace falta es el p95 del tiempo por documento de la cadena completa —bajada real
de Drive, parseo, chunking y embedding— y no hubo unidad de prueba con un corpus
representativo ni un servicio de embeddings real contra el cual correrla. Lo que
este test fija es la RELACIÓN que los dos números tienen que seguir cumpliendo,
de modo que mover cualquiera de los dos —el techo hacia arriba, o la ventana del
janitor hacia abajo— haga fallar algo en vez de reabrir R5 en silencio.

POR QUÉ LA INVARIANTE ES ÉSA
-----------------------------
`reconcile_orphaned_sources` marca huérfana toda fuente no terminal cuyo
`updated_at` quedó atrás más de `reconcile_stale_after_seconds`, y
`sources.updated_at` lo mueve un TRIGGER `BEFORE UPDATE`: una fila `queued` que
espera en la cola **no se refresca**. Con `max_jobs = 1` la fila en la posición
*k* espera la suma de las *k−1* anteriores, así que con un tiempo por documento
*p* toda fila con `k·p` mayor que la ventana cae en el barrido. El techo de cola
en vuelo es exactamente la cota de *k*.

El 0,5 es margen, no precisión: el p95 de abajo es una SUPOSICIÓN declarada,
tomada de la cuenta que el propio design hace en §R5, y un margen de 2× es lo
que evita que un p95 real algo peor que el supuesto convierta la invariante en
falsa el mismo día que se mide.
"""

from __future__ import annotations

from mobeats_kb.api.settings import Settings

#: Segundos por documento que el design usa en §R5 para su propia cuenta
#: ("con un p de 60 s eso ocurre a partir de la fila ~120"). NO ES UNA MEDICIÓN,
#: y al cierre de la tarea 4.6 SIGUE sin serlo. Cuando exista una medición real
#: —un corpus representativo en la unidad de prueba, con el worker apuntando a
#: un servicio de embeddings real— este número se reemplaza por el p95 observado
#: y el test dice si el techo vigente sigue siendo legal.
ASSUMED_P95_SECONDS = 60

#: La mitad de la ventana. Margen explícito, por lo de arriba.
SAFETY_FACTOR = 0.5


def test_drive_sync_in_flight_ceiling_stays_below_the_janitor_staleness_window() -> None:
    settings = Settings()

    worst_case_wait = settings.drive_sync_max_in_flight * ASSUMED_P95_SECONDS
    janitor_budget = SAFETY_FACTOR * settings.reconcile_stale_after_seconds

    assert worst_case_wait < janitor_budget, (
        f"DRIVE_SYNC_MAX_IN_FLIGHT={settings.drive_sync_max_in_flight} con un p95 supuesto de "
        f"{ASSUMED_P95_SECONDS}s deja la última fila esperando {worst_case_wait}s, que ya no cabe "
        f"en {janitor_budget}s (la mitad de reconcile_stale_after_seconds="
        f"{settings.reconcile_stale_after_seconds}). Una fuente sana terminaría reconciliada como "
        "huérfana. Bajá el techo, subí la ventana, o medí el p95 real (sigue sin medir) y "
        "actualizá "
        "ASSUMED_P95_SECONDS con el número medido."
    )


def test_the_invariant_is_falsifiable_at_the_documented_boundary() -> None:
    """La aserción de arriba PUEDE fallar, y acá está el punto donde falla.

    Sin este test, un techo de 20 contra una ventana de 7200 pasa con tanto
    margen que la aserción es indistinguible de una que no puede fallar — que es
    exactamente la forma de los tres tests vacuos que este repo ya se comió. El
    número de abajo es el primer techo ilegal, calculado, no estimado.
    """
    settings = Settings()

    first_illegal_ceiling = int(
        SAFETY_FACTOR * settings.reconcile_stale_after_seconds / ASSUMED_P95_SECONDS
    )

    assert settings.drive_sync_max_in_flight < first_illegal_ceiling
    assert first_illegal_ceiling * ASSUMED_P95_SECONDS >= (
        SAFETY_FACTOR * settings.reconcile_stale_after_seconds
    )
