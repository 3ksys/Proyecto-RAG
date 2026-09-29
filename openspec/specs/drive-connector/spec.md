# Spec: drive-connector

> **Capability nueva.** No existe spec previo, así que este archivo es un spec completo, no un
> delta. Base: `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/proposal.md` (D1, D3, D5, D10) y
> `docs/setup/service-account-drive-unidad-compartida.md`.
>
> **Producido al archivar `drive-shared-drive-sync`** (carril Grande, archivado el 2026-09-17).
> Copia literal del delta de origen `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/specs/drive-connector/spec.md`:
> no se reescribió, reordenó ni tradujo nada, salvo los bloques explícitamente rotulados
> **Límite residual declarado**, que el archive trajo desde `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`
> para que vivan donde un lector del requirement los encuentra. Evidencia completa, alcance del
> review y trabajo abierto en ese ledger y en `sdd/drive-shared-drive-sync/archive-report` (Engram).

## Purpose

Define el puerto de Drive y el contrato de su adapter: cómo se obtiene la credencial, qué
operaciones expone, y cuál es la **verificación de accesibilidad** que UC-A2 exige antes de
persistir un link. No define el motor de sincronización (ver `drive-sync`).

## Requirements

### Requirement: credencial-de-drive-por-wif-sin-claves-almacenadas

El acceso a Drive MUST autenticarse impersonando la service account de Tekiio mediante Workload
Identity Federation desde la identidad del pod (IRSA). El sistema MUST NOT almacenar, montar ni
leer una clave privada de service account (JSON key) en ningún Secret, ConfigMap, variable de
entorno o archivo. La configuración MUST ser exclusivamente no sensible: audiencia del pool,
proveedor, email de la SA a impersonar y scopes. El scope de Drive MUST ser de **solo lectura**.

Si la credencial no puede obtenerse, el adapter MUST fallar de forma explícita y distinguible de
"el archivo no existe": un fallo de credencial MUST NOT propagarse como ausencia de contenido.

#### Scenario: la configuración no admite una clave privada

- **GIVEN** la configuración del adapter de Drive
- **WHEN** se enumeran sus campos y los Secrets que el chart monta para el worker
- **THEN** ninguno acepta ni contiene material de clave privada de service account
- **AND** el scope solicitado es de solo lectura
- _Verificación pytest:_ `test_drive_credentials_never_accept_a_service_account_private_key` — **a crear**

#### Scenario: un fallo de credencial no se confunde con contenido ausente

- **GIVEN** un proveedor de credenciales que falla al impersonar
- **WHEN** el adapter intenta cualquier operación de lectura
- **THEN** lanza un error de credencial distinguible por tipo
- **AND** NO devuelve una lista vacía ni un resultado "no encontrado"
- _Verificación pytest:_ `test_drive_credential_failure_is_not_reported_as_missing_content` — **a crear**

### Requirement: driveport-expone-listado-descarga-export-y-cambios

MUST existir un puerto `DrivePort` en la capa de aplicación con, como mínimo: obtener metadatos de
un archivo, descargar contenido binario, **exportar** un nativo de Google a un MIME soportado por
los parsers vigentes, obtener un token de arranque de cambios y listar cambios desde un token. El
adapter concreto MUST operar con soporte de unidades compartidas (`supportsAllDrives`) en toda
llamada, e `includeItemsFromAllDrives` donde la API lo requiera.

Ningún use case MUST depender directamente del SDK/cliente HTTP de Google: la dependencia MUST ser
solo sobre el puerto, igual que el resto de la arquitectura hexagonal del repo.

#### Scenario: el use case de validación depende solo del puerto

- **GIVEN** el grafo de imports de los use cases que tocan Drive
- **WHEN** se inspeccionan sus dependencias
- **THEN** ninguno importa el cliente de Google directamente
- _Verificación pytest:_ `test_drive_use_cases_depend_only_on_the_drive_port` — **a crear**

#### Scenario: toda llamada declara soporte de unidades compartidas

- **GIVEN** un doble que captura los parámetros de cada llamada del adapter
- **WHEN** se ejecutan listado, metadatos y cambios
- **THEN** todas llevan `supportsAllDrives=true`
- _Verificación pytest:_ `test_drive_adapter_always_requests_shared_drive_support` — **a crear**

### Requirement: verificacion-de-accesibilidad-es-lectura-efectiva

"Accesible" MUST significar que la service account tiene **lectura efectiva** sobre la carpeta
referida por el link (D5). Una URL bien formada o la mera existencia de la carpeta MUST NOT contar
como accesible. La verificación MUST: parsear el link a un identificador de carpeta, resolver la
unidad compartida a la que pertenece (`driveId`), y confirmar que la SA puede listar su contenido.

La verificación MUST devolver, además del veredicto, la identidad resuelta (`driveId` y `folderId`)
para que el llamador la persista. Un veredicto negativo MUST distinguir al menos tres causas:
link no parseable, carpeta inexistente (404) y acceso denegado (403).

#### Scenario: un link legible por la SA resuelve identidad

- **GIVEN** un link a una carpeta de una unidad compartida donde la SA es Lector
- **WHEN** se verifica la accesibilidad
- **THEN** el veredicto es accesible
- **AND** devuelve `driveId` y `folderId` no vacíos
- _Verificación pytest:_ `test_drive_accessibility_check_returns_drive_id_and_folder_id` — **a crear**

#### Scenario: una URL bien formada sin permisos NO es accesible

- **GIVEN** un link sintácticamente válido a una carpeta donde la SA no fue compartida
- **WHEN** se verifica la accesibilidad
- **THEN** el veredicto es inaccesible con causa "acceso denegado"
- _Verificación pytest:_ `test_drive_accessibility_check_rejects_a_well_formed_but_unreadable_link` — **a crear**

#### Scenario: un link no parseable se rechaza sin llamar a Drive

- **GIVEN** un string que no contiene ningún identificador de carpeta de Drive
- **WHEN** se verifica la accesibilidad
- **THEN** el veredicto es inaccesible con causa "link no parseable"
- **AND** no se realizó ninguna llamada de red
- _Verificación pytest:_ `test_drive_accessibility_check_rejects_an_unparseable_link_without_network` — **a crear**

### Requirement: export-de-nativos-de-google-a-un-mime-soportado

Los archivos nativos de Google (Documentos, Hojas de cálculo, Presentaciones) MUST ingerirse vía
`files.export` a un MIME que los parsers vigentes ya soportan; MUST NOT intentarse su descarga
binaria directa. Un MIME nativo sin mapeo de export definido MUST marcarse como no soportado y
registrar la fuente como fallida con motivo explícito, nunca ingerirse vacía.

> **R3 — RÓTULO DEFINITIVO, resuelto en la tarea 4.4: `files.export` NO ESTÁ EJERCITADO CONTRA LA
> API REAL DE DRIVE.**
>
> La unidad de prueba de Tekiio no contenía ningún nativo de Google en todo el ciclo, así que la
> condición que este bloque dejaba abierta ("si no hay un Google Doc real antes de apply") se
> resolvió por la negativa. Los dos escenarios de abajo se entregan contra un **doble de contrato**
> (`tests/unit/test_sync_drive_corpus.py`, `FakeDrive.export`), y eso prueba que el motor **elige**
> exportar y **cómo** clasifica un MIME sin mapeo — nunca que la llamada real a `files.export`
> devuelva lo que el mapeo asume, ni que un export grande caiga en `DriveExportTooLarge` donde el
> adapter lo espera.
>
> **Un doble NO es evidencia de integración, y esta unidad no se marca como verificada contra la
> API por el hecho de que sus tests estén en verde.** Lo que falta es un archivo, no código: subir
> un Google Doc a la unidad compartida y volver a correr los dos escenarios contra el conector
> real. Hasta entonces, el riesgo vive y está declarado acá, que es el único lugar donde un lector
> del requirement lo va a encontrar.

> **Límite residual declarado (C-2), del ledger del review — no normativo.** El techo de tamaño
> del export **no protege la memoria del worker de sync durante la transferencia**: el chequeo es
> **post-transferencia**, porque acotar la lectura exigiría cambiar la firma del puerto. Registrado
> en `openspec/changes/archive/2026-09-17-drive-shared-drive-sync/reviews/ledger.md`.

#### Scenario: un Google Doc se exporta en vez de descargarse

- **GIVEN** un archivo con MIME nativo de Google Docs
- **WHEN** el conector obtiene su contenido
- **THEN** usa la operación de export con un MIME soportado por los parsers
- **AND** no invoca la descarga binaria directa
- _Verificación pytest:_ `test_google_native_file_is_exported_not_downloaded` — **a crear**

#### Scenario: un MIME nativo sin mapeo no produce una fuente vacía

- **GIVEN** un archivo con un MIME nativo sin mapeo de export
- **WHEN** el conector intenta obtener su contenido
- **THEN** la fuente queda marcada como fallida con motivo "MIME no soportado"
- **AND** no se persisten chunks para esa fuente
- _Verificación pytest:_ `test_unmapped_native_mime_fails_the_source_instead_of_ingesting_empty` — **a crear**

### Requirement: desambiguacion-404-vs-403-ante-una-senal-de-removido

Antes de actuar sobre una señal de `removed` del feed de cambios, el sistema MUST consultar el
archivo con la credencial vigente y distinguir **404 (el archivo desapareció)** de **403 (perdimos
acceso)**. Una pérdida de acceso MUST NOT tratarse como borrado (D10, R1). Cualquier otro error
(5xx, timeout, cuota) MUST tratarse como indeterminado y MUST NOT disparar ninguna acción
destructiva ni de soft-delete; la decisión se pospone a la corrida siguiente.

#### Scenario: un 403 no se interpreta como borrado

- **GIVEN** una señal de `removed` para un archivo cuyo `files.get` responde 403
- **WHEN** el conector clasifica la señal
- **THEN** la clasificación es "acceso perdido"
- **AND** NO es "borrado"
- _Verificación pytest:_ `test_removed_signal_with_403_is_classified_as_access_lost_not_deleted` — **a crear**

#### Scenario: un 404 sí es desaparición

- **GIVEN** una señal de `removed` para un archivo cuyo `files.get` responde 404
- **WHEN** el conector clasifica la señal
- **THEN** la clasificación es "desaparecido"
- _Verificación pytest:_ `test_removed_signal_with_404_is_classified_as_gone` — **a crear**

#### Scenario: un error transitorio queda indeterminado

- **GIVEN** una señal de `removed` cuyo `files.get` responde 503
- **WHEN** el conector clasifica la señal
- **THEN** la clasificación es "indeterminado" y no habilita ninguna acción sobre el contenido
- _Verificación pytest:_ `test_removed_signal_with_transient_error_stays_undetermined` — **a crear**

---

### Requirement: el-feed-de-cambios-distingue-cambios-de-archivo-de-cambios-de-la-unidad

El adapter MUST pedir `changeType` en la selección de campos de `changes.list` y MUST llevarlo al
DTO del puerto (`DriveChange.change_type`), sin decidir nada con él: igual que `removed`, es una
señal cruda y la decisión es del motor. Según la API de Drive v3, `changeType` vale `file` o
`drive`; un cambio `drive` es sobre la **unidad compartida misma** (nombre, miembros,
configuración) y no trae `fileId` ni `file`.

Motivo (incidente del 2026-09-29): sin `changeType`, un cambio de la unidad llegaba al motor como
un cambio de archivo con id vacío, y desde las 13:50 todas las corridas del corpus fallaban.

#### Scenario: un cambio de la unidad llega marcado y sin archivo

- **GIVEN** una página de `changes.list` con un cambio `changeType: "drive"` sin `fileId` y dos
  cambios de archivo
- **WHEN** el adapter la lee
- **THEN** el `fields` pedido incluye `changeType`
- **AND** el cambio de la unidad llega con `change_type == "drive"`, id vacío y sin archivo
- **AND** los cambios de archivo llegan con `change_type == "file"` y su id
- _Verificación pytest:_ `test_drive_adapter_marks_a_shared_drive_change_and_requests_its_change_type` — **EXISTENTE**

### Requirement: ninguna-llamada-por-archivo-sale-con-un-id-vacio

Toda llamada del adapter a `/files/{id}` (metadatos, padres, descarga, export y la verificación de
accesibilidad) MUST rechazar un id vacío o en blanco con un error propio (`DriveInvalidFileId`)
**antes** de construir el pedido. Un id vacío convierte `/files/{id}` en `/files/`, el endpoint de
**listado**, y Drive contesta 400 ("Invalid field selection id") porque la selección de campos de
un archivo no vale ahí.

Es defensa en profundidad: el motor ya no pide un id vacío
(`drive-sync §un-cambio-que-no-es-de-archivo-no-aborta-la-corrida`), pero si otro llamador lo
hiciera, el error dice qué pasó en vez de un 400 genérico de Drive.

#### Scenario: un id vacío o en blanco no hace ningún pedido

- **GIVEN** un doble HTTP que contesta el 400 real de Drive para `/files/`
- **WHEN** se llama `get_file`, `get_parents`, `download` o `export` con `""` o `"  "`
- **THEN** se levanta `DriveInvalidFileId`
- **AND** no sale ningún pedido HTTP
- _Verificación pytest:_ `test_drive_adapter_refuses_a_blank_file_id_without_any_request` — **EXISTENTE**
