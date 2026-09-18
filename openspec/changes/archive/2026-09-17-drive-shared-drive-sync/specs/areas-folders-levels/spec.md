# Delta for areas-folders-levels

Base: `openspec/specs/areas-folders-levels/spec.md`.

## Nota de encabezado (normativa para el archive, no es un Requirement)

El blockquote de encabezado de la spec merge (`:6-8`) declara:

> **Fuera de alcance declarado:** la integración real con Google Drive (adapter, validación del
> link de UC-A2, detección de cambios, ruta relativa §7.1).

Esas cuatro exclusiones MUST retirarse del encabezado y reemplazarse por un puntero a las
capabilities que las implementan (`drive-connector`, `drive-sync`) y al requirement
`put-carpetas-vincula-o-cambia-el-link-de-drive` de `api-endpoints`. Dejar el encabezado como estaba
convierte en falsa una declaración de alcance que el resto del repo cita — es exactamente el defecto
de MUST colgado que este delta existe para cerrar.

> **YA APLICADO en la tarea 5.1 de esta misma rama**, no pendiente para el archive. Este delta decía
> *"al archivar este cambio"* y la tarea 5.1 decía *"retirar del encabezado"*: una contradicción de
> momento, no de contenido. Se resolvió a favor de 5.1 porque la rama ya lleva la implementación, así
> que el encabezado viejo era falso **en esta rama**, no sólo después del archive. El archive MUST
> **verificar** el texto, no volver a aplicarlo: reaplicarlo sobre el encabezado nuevo no encuentra
> el literal viejo, y un reemplazo que no matchea se ve exactamente igual que uno exitoso.
>
> Lo escrito NO nombra rutas de archivo de `openspec/specs/drive-connector/` ni
> `openspec/specs/drive-sync/`, que no existen hasta el archive: nombra las **capabilities** y el
> cambio que las trae. Un puntero a un archivo inexistente habría sido la misma referencia colgada
> que este delta viene a cerrar.

La frase *"Las 3 carpetas se crean **sin vincular**, que §1 declara estado válido"* **se conserva**:
sigue siendo verdadera y el requirement `carpeta-sin-vincular-no-es-estado-de-error` sigue vigente
sin cambios.

## ADDED Requirements

### Requirement: una-carpeta-vinculada-tiene-identidad-de-drive-resuelta

Una carpeta MUST considerarse vinculada **sólo** si, además del link, tiene persistida la identidad
resuelta de Drive (`driveId` y `folderId`) verificada con lectura efectiva de la service account. El
link por sí solo MUST NOT bastar: es texto libre escrito por un humano y no es un identificador
estable.

En consecuencia, el estado de una carpeta MUST ser binario y sin zona gris: o está **sin vincular**
(sin link y sin identidad) o está **vinculada y verificada** (link + identidad). MUST NOT existir el
estado intermedio "tiene link pero no se sabe si sirve", que es lo que el sistema producía antes de
este ciclo.

Desvincular una carpeta MUST limpiar link e identidad juntos, y MUST NOT borrar ni purgar el
contenido ya ingerido desde ella.

#### Scenario: no existe carpeta con link pero sin identidad resuelta

- **GIVEN** cualquier área del sistema tras aplicar el cambio
- **WHEN** se enumeran sus carpetas
- **THEN** ninguna tiene `drive_link` no nulo con `driveId` o `folderId` nulos
- _Verificación pytest:_ `test_no_folder_has_a_link_without_resolved_drive_identity` — **a crear**

#### Scenario: el conteo de carpetas vinculadas cuenta sólo las verificadas

- **GIVEN** un área cuyo intento de vincular `C` fue rechazado por inaccesible
- **WHEN** `GET /areas`
- **THEN** `folders_linked_count` de esa área no incluye a `C`
- _Verificación pytest:_ `test_folders_linked_count_counts_only_verified_links` — **a crear**

#### Scenario: desvincular no destruye el contenido ya ingerido

- **GIVEN** una carpeta vinculada con fuentes ya ingeridas desde Drive
- **WHEN** se desvincula la carpeta
- **THEN** link e identidad quedan nulos
- **AND** las fuentes ingeridas y su copia cruda siguen existiendo
- _Verificación pytest:_ `test_unlinking_a_folder_keeps_the_already_ingested_content` — **a crear**
