"""drive-sync-event-log — la bitacora del sync: 2 tablas append-only y el retiro de 2 columnas.

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
Create Date: 2026-09-18

QUE AGREGA
----------
1. ``drive_sync_file_events`` — un evento por transicion de archivo (D1, grano
   fino). Es la tabla mas grande que este sistema va a tener.
2. ``drive_sync_runs``        — un resumen por corrida (D1, grano grueso). El
   resumen de un tick NO es una fila de eventos: son dos preguntas distintas.
3. Los GRANTs **asimetricos** que hacen que "append-only" sea una propiedad de
   privilegios y no una convencion de codigo (D10).

QUE RETIRA, Y POR QUE VA EN LA MISMA MIGRACION
-----------------------------------------------
``drive_sync_cursor.consecutive_failures`` y ``.last_dispatched_at`` (D6). Las
dos estaban MUERTAS: declaradas, leidas y reseteadas a cero, nunca incrementadas
ni escritas. Un contador de fallos que solo puede valer 0 no es una senal, es
ruido con nombre de senal — habia incluso un test que asserteaba ``== 0`` y no
podia fallar.

Van en ESTA migracion y no en una propia porque la bitacora es lo que las
reemplaza, y con mejor respuesta: "fallos consecutivos" es un ``count(*)`` sobre
``drive_sync_runs`` desde la ultima ``ok``, y "ultimo despacho" es un
``max(occurred_at)`` con ``code = 'dispatched'``. Separarlas en dos revisiones
dejaria una ventana en la que el dato no lo contesta ninguna de las dos.

LAS TRES TRAMPAS DE LA PLANTILLA, QUE ACA VALEN IGUAL
------------------------------------------------------
Molde: ``20260916_0001_a0b1c2d3e4f5_drive_sync_state.py``.

1. **El ``NULLIF`` no es adorno.** En una conexion del pool el GUC devuelve
   cadena vacia despues del reset del COMMIT, y ``''::uuid`` es un cast que
   revienta (500). ``NULLIF`` lo mapea a NULL, ``org_id = NULL`` es falso, y la
   tabla devuelve 0 filas — fail-closed, que es lo que el spec exige.
2. **La FK compuesta tampoco.** La validacion de una FK **no** pasa por RLS, asi
   que sin ``(collection_id, org_id)`` una fila del org A podria apuntar a una
   collection del org B y ninguna policy lo impediria.
3. **La policy va SIN clausula ``TO``, y eso es deliberado.** Precisamente
   porque ``tenant_isolation_*`` no lleva ``TO``, alcanza a TODOS los roles,
   incluido ``mobeats_drive_sync``: el rol de barrido puede escribir, pero
   **atado a su GUC**, nunca cross-tenant. Agregarle ``TO mobeats_app`` "para
   ordenarla" tiene dos efectos y los dos son malos — el barrido deja de estar
   alcanzado, y como RLS sin policy aplicable niega todo, el motor **deja de
   escribir la bitacora** sin que ningun test de unidad con dobles lo note.
   Lo fija ``test_sweep_role_inserts_events_only_when_the_org_guc_is_set``.

LO QUE ESTA MIGRACION **NO** HACE, Y ES DELIBERADO
---------------------------------------------------
* **No crea ``UNIQUE (id, org_id)``**, contra la plantilla. Desviacion declarada
  (D3): ese indice existe para habilitar FKs compuestas desde tablas HIJAS, y
  nadie referencia a la bitacora. Seria un segundo indice sobre la tabla mas
  grande del sistema, con costo en cada escritura y cero lectores. Lo normativo
  del spec es RLS ``ENABLE``+``FORCE``, policy por ``org_id``, FKs compuestas y
  fail-closed; ese ``UNIQUE`` no.
* **No crea un cuarto indice.** Son tres, y son las tres preguntas reales (D3).
  Con retencion infinita, cada indice de mas se paga en cada fila, para siempre.
* **No crea purga, TTL ni particionado.** La retencion es infinita por decision
  del usuario. Lo que la hace sostenible es la fila angosta y la senal de
  deterioro (``events_emitted``), no un borrado silencioso.
* **No importa ``EVENT_CODES``**, aunque el modulo existe y el import seria
  legal. Una migracion que importa codigo de aplicacion vivo cambia
  RETROACTIVAMENTE lo que significa una revision ya aplicada: al agregarse un
  codigo 26, una base recien creada tendria un ``CHECK`` distinto al de una base
  migrada, con el mismo ``version_num``. La lista va congelada aca y
  ``test_the_event_log_check_lists_exactly_the_python_vocabulary`` es lo que
  mantiene honesta la copia.

CONTRATO DE ROLLBACK
--------------------
``downgrade()`` dropea las dos tablas y **recrea** las dos columnas del cursor.
No toca ``sources``, ``chunks`` ni ``collections``, asi que no destruye
contenido ingerido. Lo unico que se pierde al bajar es la bitacora misma, que
es historia y no estado: ninguna maquina de estados la lee.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d3e4f5a6b7c8"
down_revision: str = "c2d3e4f5a6b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# El predicado B2 endurecido, escrito UNA vez. Repetirlo a mano en cuatro
# lugares es como se cuela un `current_setting` sin `NULLIF` en el quinto.
_TENANT_PREDICATE = "org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"

_LOG_TABLES = ("drive_sync_file_events", "drive_sync_runs")

# El vocabulario cerrado (D2/D13), CONGELADO. Dueno del conjunto:
# `application/services/drive_sync_events.py`. La copia se mantiene honesta por
# test, no por import — ver el encabezado.
_EVENT_CODES = (
    # Descubrimiento
    "discovered_initial",
    "discovered_feed",
    "unattributed",
    "tombstoned_skipped",
    # Carpeta
    "folder_listing",
    "folder_active",
    "folder_listing_failed",
    "folder_deferred_lock",
    # Despacho
    "dispatched",
    "skipped_same_hash",
    "repoint_failed",
    "name_collision",
    "budget_starved",
    # Gobierno
    "suspended",
    "lifted",
    "removed_in_drive",
    "access_lost",
    "undetermined",
    "cursor_held",
    "cut_deferred_in_flight",
    # Fallo terminal
    "fetch_failed",
    "export_unsupported",
    "too_large",
    # Chunks
    "chunks_archived",
    "chunks_purged",
)

_SEVERITIES = ("info", "warning", "error")

# `corpus` es el tick del cron sobre una unidad; `initial` es el listado de una
# carpeta recien vinculada. Son dos corridas con contadores distintos, y por eso
# el resumen las distingue en vez de promediarlas.
_RUN_KINDS = ("corpus", "initial")

# `deferred` y `skipped_locked` NO son fallos: son el sistema comportandose
# (D21, el cursor es el mutex). Meterlos en `failed` haria que un tick sano
# contara como una falla.
_RUN_OUTCOMES = ("ok", "failed", "skipped_locked", "deferred")

# El ancho maximo del mensaje. Lo declara el modulo del vocabulario
# (`MESSAGE_MAX_LENGTH`); la base lo repite porque el emisor es el que un call
# site futuro puede saltear.
_MESSAGE_MAX_LENGTH = 2000

# Las dos columnas que D6 retira, y que el downgrade recrea.
_DEAD_CURSOR_COLUMNS = ("consecutive_failures", "last_dispatched_at")


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    # ---- 1. resumen por corrida (D1, grano grueso) -------------------------- #
    # `collection_id` es NULL para una corrida de corpus: el tick recorre la
    # unidad entera, no una carpeta. `drive_id` es NULL para el listado inicial
    # de una carpeta cuya identidad de unidad todavia no se resolvio.
    #
    # `events_emitted` existe por una razon operativa concreta (D3): nadie midio
    # todavia una carpeta real, y la primera corrida inicial la mide sola. Es la
    # senal que reabre la discusion de retencion, y sin ella esa discusion
    # empezaria el dia que la tabla ya duele.
    op.execute(
        f"""
        CREATE TABLE drive_sync_runs (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            org_id         uuid NOT NULL REFERENCES orgs(id),
            run_id         uuid NOT NULL,
            kind           text NOT NULL CHECK (kind IN ({_in_list(_RUN_KINDS)})),
            drive_id       text,
            collection_id  uuid,
            started_at     timestamptz NOT NULL DEFAULT now(),
            finished_at    timestamptz,
            outcome        text CHECK (outcome IS NULL
                             OR outcome IN ({_in_list(_RUN_OUTCOMES)})),
            drained        integer NOT NULL DEFAULT 0,
            dispatched     integer NOT NULL DEFAULT 0,
            skipped        integer NOT NULL DEFAULT 0,
            failed         integer NOT NULL DEFAULT 0,
            listed         integer NOT NULL DEFAULT 0,
            events_emitted integer NOT NULL DEFAULT 0,
            error_code     text,
            FOREIGN KEY (collection_id, org_id) REFERENCES collections(id, org_id)
        )
        """
    )

    # ---- 2. el evento por archivo (D1, grano fino) -------------------------- #
    # `seq` es el DESEMPATE del keyset (D4): `occurred_at` viene de `now()`, que
    # es el instante de la TRANSACCION, asi que un lote entero comparte
    # timestamp al microsegundo. Sin un desempate monotono, una pagina podria
    # repetir o saltear filas exactamente en el borde del lote.
    #
    # `collection_id`, `file_id` y `source_id` son NULLABLE POR DISENO, cada uno
    # por un motivo distinto y normado:
    #   - `collection_id` NULL es el caso `unattributed` — un archivo fuera de
    #     toda carpeta vinculada, que hoy no deja ninguna traza;
    #   - `file_id` NULL son los eventos de CARPETA (`folder_listing`, ...);
    #   - `source_id` NULL es el intervalo entre la intencion y la fuente.
    # Con `MATCH SIMPLE` (el default) una FK compuesta con una columna NULL no
    # se valida, que es justo lo que esos tres casos necesitan — mismo patron
    # que `conversation_messages` (`20260820_0001:149-169`).
    #
    # `payload` lleva SOLO los hechos extra declarados por codigo
    # (`EVENT_PAYLOAD_KEYS`). Lo que ya es columna no se repite ahi: con
    # retencion infinita, repetir un dato es pagarlo dos veces en cada fila.
    op.execute(
        f"""
        CREATE TABLE drive_sync_file_events (
            id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            seq           bigint GENERATED ALWAYS AS IDENTITY,
            org_id        uuid NOT NULL REFERENCES orgs(id),
            run_id        uuid NOT NULL,
            collection_id uuid,
            file_id       text,
            source_id     uuid,
            code          text NOT NULL CHECK (code IN ({_in_list(_EVENT_CODES)})),
            severity      text NOT NULL CHECK (severity IN ({_in_list(_SEVERITIES)})),
            occurred_at   timestamptz NOT NULL DEFAULT now(),
            message       text CHECK (message IS NULL
                            OR length(message) <= {_MESSAGE_MAX_LENGTH}),
            payload       jsonb NOT NULL DEFAULT '{{}}',
            FOREIGN KEY (collection_id, org_id) REFERENCES collections(id, org_id),
            FOREIGN KEY (source_id, org_id) REFERENCES sources(id, org_id)
        )
        """
    )

    # ---- 3. los indices de D3 ------------------------------------------------ #
    # Son las preguntas que alguien hace de verdad. Todos llevan
    # `occurred_at`, lo que deja la tabla PARTICIONABLE despues por
    # `RANGE (occurred_at)` sin rehacerlos — pero hoy no se particiona.
    op.execute(
        "CREATE INDEX ix_drive_sync_file_events_listing ON drive_sync_file_events "
        "(org_id, collection_id, occurred_at DESC, seq DESC)"
    )
    op.execute(
        "CREATE INDEX ix_drive_sync_file_events_file ON drive_sync_file_events "
        "(org_id, file_id, occurred_at DESC)"
    )
    op.execute("CREATE INDEX ix_drive_sync_file_events_run ON drive_sync_file_events (run_id)")

    # EL CUARTO INDICE, Y ES PARCIAL. D3 decia "tres indices y ninguno mas", y
    # ese conteo daba por supuesto que toda fila tiene coleccion. TRES de los
    # 25 codigos no la tienen — `unattributed`, `cursor_held` y
    # `budget_starved` —, y una igualdad contra NULL nunca es verdadera, asi
    # que esas filas eran PERMANENTEMENTE ilegibles para el listado.
    #
    # NO ALCANZA CON EL INDICE DE ARRIBA, Y ESO ESTA MEDIDO, no deducido.
    # `collection_id IS NULL` no es una igualdad, asi que el planificador no
    # puede tratar esa columna como constante: las pathkeys de
    # `ix_drive_sync_file_events_listing` arrancan en `collection_id` y no
    # matchean el `ORDER BY occurred_at DESC, seq DESC`. Con 10.000 filas del
    # bucket y `enable_bitmapscan=off` para forzarlo, el plan SIGUE agregando
    # un `Sort`: 1146 buffers, 11,9 ms. Con este indice parcial es un Index
    # Scan ordenado: 8 buffers, 0,08 ms.
    #
    # UN `Sort` AHI NO ES UNA INEFICIENCIA: es el `COUNT(*)` de D4 con otro
    # nombre. La retencion es infinita, asi que ese costo crece para siempre.
    #
    # Y ES PARCIAL JUSTAMENTE PARA NO CONTRADECIR A D3: indexa solo el
    # subconjunto sin coleccion, asi que el costo de escritura que D3 acota no
    # lo paga ninguna de las filas de los otros 22 codigos.
    op.execute(
        "CREATE INDEX ix_drive_sync_file_events_unattributed ON drive_sync_file_events "
        "(org_id, occurred_at DESC, seq DESC) WHERE collection_id IS NULL"
    )

    # ---- 4. GRANTs asimetricos (D10) --------------------------------------- #
    # A NADIE se le da `UPDATE` ni `DELETE`: no existe camino de codigo capaz de
    # editar o borrar una fila, y aflojarlo exige una migracion explicita y
    # auditable. La API solo LEE — la bitacora es la voz del motor.
    for table in _LOG_TABLES:
        op.execute(f"GRANT SELECT ON {table} TO mobeats_app")
        op.execute(f"GRANT SELECT, INSERT ON {table} TO mobeats_drive_sync")

    # ---- 5. ENABLE **y** FORCE RLS ----------------------------------------- #
    for table in _LOG_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # ---- 6. policies de aislamiento, SIN clausula TO (ver encabezado) ------- #
    for table in _LOG_TABLES:
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table} FOR ALL
                USING      ({_TENANT_PREDICATE})
                WITH CHECK ({_TENANT_PREDICATE})
            """
        )

    # ---- 7. D6: se van las dos columnas muertas del cursor ------------------ #
    for column in _DEAD_CURSOR_COLUMNS:
        op.execute(f"ALTER TABLE drive_sync_cursor DROP COLUMN IF EXISTS {column}")


def downgrade() -> None:
    # Las columnas vuelven con su tipo y su default originales
    # (`20260916_0001:107-108`), para que bajar deje el cursor exactamente como
    # estaba y no una version "parecida".
    op.execute(
        "ALTER TABLE drive_sync_cursor ADD COLUMN IF NOT EXISTS last_dispatched_at timestamptz"
    )
    op.execute(
        "ALTER TABLE drive_sync_cursor ADD COLUMN IF NOT EXISTS "
        "consecutive_failures integer NOT NULL DEFAULT 0"
    )

    for table in _LOG_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")

    # Los indices y los privilegios se van con la tabla; se dropean igual de
    # forma explicita porque un `DROP INDEX` que sobra es inocuo y un indice
    # huerfano por un rename futuro no lo seria.
    for index in (
        "ix_drive_sync_file_events_unattributed",
        "ix_drive_sync_file_events_run",
        "ix_drive_sync_file_events_file",
        "ix_drive_sync_file_events_listing",
    ):
        op.execute(f"DROP INDEX IF EXISTS {index}")

    # Ninguna de las dos referencia a la otra, pero el orden se conserva
    # explicito para que agregar una FK interna no rompa el downgrade en
    # silencio.
    for table in _LOG_TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
