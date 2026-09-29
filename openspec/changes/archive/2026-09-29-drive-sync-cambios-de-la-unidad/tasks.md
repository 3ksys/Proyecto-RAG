# Tasks: drive-sync-cambios-de-la-unidad

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS). Bug urgente de producción
(dev). **Modo TDD estricto**: cada unidad lleva su RED observado antes del GREEN. La guarda de id
vacío es una frontera: la mutación es obligatoria.

## Causa (log de producción, 2026-09-29 13:50 en adelante)

`_drain` → `_drain_change` → `get_file("")` → `/files/` → Drive 400 "Invalid field selection id"
(`invalidParameter`, `fields`) → `run FAILED`, cursor sin avanzar. El feed traía un cambio
`changeType: "drive"` (cambio de la unidad compartida) que no trae `fileId` ni `file`; el adapter
no pedía `changeType` y lo mapeaba a `DriveChange(file_id="")`. Cada tick veía el mismo cambio,
abortaba antes del despacho y los `discovered_feed` quedaban `pending`.

## Diseño resuelto

- **D1 — Dónde se descarta: se MARCA en el adapter y se DESCARTA en `_drain`.** El adapter pide
  `changes(changeType,driveId,fileId,removed,file(...))` y lleva `change_type` al DTO
  (`DriveChange.change_type`, default `"file"` para que los ~29 constructores existentes no
  cambien). `_drain` saltea con `_is_file_change` (`change_type == "file"` **y** id no en blanco) y
  deja una línea INFO `drive_sync_change_skipped` con `change_type`, `removed`, `org_id`,
  `drive_id`. Justificación: el adapter ya documenta que lleva `removed` **crudo** porque la
  decisión es del motor; el tipo de cambio es la misma clase de señal. Descartar en `_drain` además
  protege a cualquier implementación del puerto y se prueba con el doble del puerto.
  `driveId` se pide pero no se mapea: el motor ya sabe de qué corpus drena.
- **D2 — Defensa en profundidad** (`http_drive_adapter.py`): helper `_file_path(file_id, suffix)`
  que levanta `DriveInvalidFileId` (nuevo, en `ports/drive_port.py`, subclase de `DriveError`)
  antes de construir el URL. Lo usan las cinco llamadas `/files/{id}`: `resolve_link`, `get_file`,
  `get_parents`, `download`, `export`. `resolve_link` nunca recibe un id vacío (el parser exige 6
  caracteres) y pasa igual por el helper para que no quede ninguna construcción a mano.
- **D3 — `removed=True` sin id**: también se saltea. Hoy no llegaba a Drive (no hay fila de estado
  con id vacío, así que `_on_removed_signal` retornaba antes), pero la regla es una sola.
- **D4 — Tras el deploy**: la primera corrida del corpus saltea el cambio de la unidad, termina,
  avanza el cursor y despacha los `pending` acumulados (hasta el techo en vuelo, como siempre).

## Unidades

- [x] **B1** Adapter: `changeType` en `fields` y en el DTO.
  `test_drive_adapter_marks_a_shared_drive_change_and_requests_its_change_type`.
- [x] **B2** Adapter: `_file_path` y `DriveInvalidFileId`.
  `test_drive_adapter_refuses_a_blank_file_id_without_any_request` (4 llamadas × `""`/`"  "`).
- [x] **B3** Motor: `_is_file_change` en `_drain` + log INFO.
  `test_a_shared_drive_change_does_not_abort_the_run_and_the_cursor_advances` (4 formas),
  `test_the_change_type_alone_decides_and_not_the_id_the_adapter_mapped`,
  `test_a_skipped_shared_drive_change_is_logged_at_info_with_its_change_type`,
  `test_a_shared_drive_change_through_the_real_adapter_never_requests_the_listing`.
- [x] **S1** Deltas `drive-connector` y `drive-sync`, archivado con fusión.

## Deuda (fuera de alcance, a propósito)

- **Aislar el error por cambio.** Un cambio de archivo que falla con un error irrecuperable sigue
  abortando la corrida entera sin avanzar el cursor: **un solo cambio envenenado traba toda la
  unidad**, y con ella el despacho de todos sus pendientes. Es lo que pasó acá, sólo que la causa
  era un cambio que ni siquiera era de archivo. Aislarlo cambia la semántica del cursor (hay que
  decidir qué pasa con el cambio fallido: ¿se reintenta?, ¿se registra?, ¿se salta con evento?) y
  es otro cambio.
