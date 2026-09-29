# Apply progress: drive-sync-cambios-de-la-unidad

Estado: **4/4 unidades hechas** (B1, B2, B3, S1). Docker arriba (`docker version` → 28.1.1).
Backend con `--no-cov`, salida a archivo y rc real; integración con `KB_REQUIRE_INTEGRATION=1`.

## Commits

| Commit | Unidad |
|---|---|
| `896b999` fix(drive): el adapter marca los cambios de la unidad y rechaza ids vacios sin pedir /files/ | B1, B2 |
| `32b58c9` fix(drive-sync): un cambio de la unidad compartida no aborta la corrida del corpus | B3 |
| docs(openspec): deltas, tareas y evidencia de drive-sync-cambios-de-la-unidad | S1 |
| docs(openspec): archivar drive-sync-cambios-de-la-unidad | archivo |

## Rojos observados (antes del GREEN, 14 failed / 24 passed)

Andamiaje previo sin comportamiento: `DriveChange.change_type` (default `"file"`) y la clase
`DriveInvalidFileId`, para que los rojos fueran por aserción y no por `AttributeError`/`ImportError`.

| Test | Rojo |
|---|---|
| `test_drive_adapter_marks_a_shared_drive_change_and_requests_its_change_type` | `'changeType' in 'nextPageToken,newStartPageToken,changes(fileId,removed,file(...))'` falso |
| `test_drive_adapter_refuses_a_blank_file_id_without_any_request` (8 casos) | `isinstance(..., DriveInvalidFileId)` falso: salía `Drive returned 400 for /files/: ... Invalid field selection id` (y `/files//export`) |
| `test_a_shared_drive_change_does_not_abort_the_run_and_the_cursor_advances` [cambio-de-la-unidad], [archivo-sin-fileId] | `Failed: la corrida abortó ...: Drive returned 400 for /files/: "Invalid field selection id"` |
| `test_the_change_type_alone_decides_and_not_the_id_the_adapter_mapped` | la corrida abortó con el 400 |
| `test_a_skipped_shared_drive_change_is_logged_at_info_with_its_change_type` | la corrida abortó con el 400 |
| `test_a_shared_drive_change_through_the_real_adapter_never_requests_the_listing` | `Failed: la corrida abortó como en producción: Drive returned 400 for /files/: {... "Invalid field selection id" ...}` — el incidente reproducido con el adapter HTTP real |

Pasaron ya antes del cambio, y es correcto: [unidad-removida-del-feed] y [removido-sin-fileId].
Con `removed=True` el id vacío iba a `_on_removed_signal`, que retorna antes de la red porque no hay
fila de estado con id vacío. Quedan como guard de regresión de la regla única (D3).

Los tres tests del motor que en el primer rojo salían como excepción y no como aserción se
reescribieron con `_run_or_fail`, que convierte una corrida abortada en `pytest.fail`.

## Mutación (guarda de frontera, obligatoria)

Harness con backup `cp` + sha256 antes de mutar y después de revertir (revertido con `cp`, hash
verificado en cada mutante); conteo de match == 1 por mutante. Los 8 mueren con `rc=1` y por
aserción (`Failed:` de `_run_or_fail` o `AssertionError`), ninguno por error de colección.

| Mutante | Resultado |
|---|---|
| M1 sin el descarte en `_drain` | muere, 5 failed |
| M2 `_is_file_change` sin la mitad de id en blanco | muere, 1 failed ([archivo-sin-fileId]) |
| M3 `_is_file_change` sin la mitad de `change_type` | muere, 1 failed (`test_the_change_type_alone_decides...`) |
| M4 sin la guarda de `_file_path` | muere, 8 failed |
| M5 guarda sin `strip()` | muere, 4 failed (los casos `"  "`) |
| M6 `fields` sin `changeType` | muere, 1 failed |
| M7 el DTO no lleva `changeType` | muere, 1 failed |
| M8 log del salteo a `debug` | muere, 1 failed |

## Tests dirigidos y gates

- Unit dirigido (19 archivos: todo `tests/unit/*drive*`, `test_sync_drive_corpus.py`, los que
  nombran `DriveChange`/`list_changes`/`get_file`/el adapter/el motor, y el de dependencias del
  puerto): **329 passed**.
- Integración de Drive (`test_drive_suspension_lift_retrieval`, `test_drive_sync_event_rollback`,
  `test_drive_sync_repository`, `test_drive_sync_status_endpoint`) con
  `KB_REQUIRE_INTEGRATION=1`: **31 passed, 0 skipped**, 1 min 43 s.
- `ruff check`, `ruff format --check`, `mypy src` (204 archivos), `lint-imports` (3 kept): verdes.
- Suite completa: **no corrida** (carril Chico urgente, por instrucción); queda para el pipeline.

## Documentación de Drive v3 (`changes.list`, recurso `Change`)

Contrastado con la referencia del recurso `Change` de Drive API v3 (conocimiento de la API; en
esta sesión no hubo herramienta web ni context7 disponible para re-consultarla en vivo):
`changeType` es "el tipo del cambio", con valores `file` y `drive`; `driveId` es el id de la unidad
compartida asociada al cambio; `drive` es el estado actualizado de la unidad y está presente sólo
si `changeType` es `drive`; `fileId` y `file` describen el archivo y `file` está presente sólo si el
tipo es `file` y no fue removido. Coincide con el log de producción: la entrada sin `fileId`
producía `/files/`.

## Tras el deploy

La primera corrida del corpus saltea el cambio de la unidad (línea INFO
`drive_sync_change_skipped ... change_type=drive`), termina, avanza el cursor y despacha los
`pending` acumulados hasta el techo en vuelo.
