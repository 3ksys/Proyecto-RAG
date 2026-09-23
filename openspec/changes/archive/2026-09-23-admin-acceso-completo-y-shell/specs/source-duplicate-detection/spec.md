# Delta for source-duplicate-detection

Base: `openspec/specs/source-duplicate-detection/spec.md`.

- **MODIFIED** `overwrite-mismo-tipo-y-tier-write`: la sobrescritura deja de autorizarse con
  `gestionar_fuentes_propias` y pasa al **sujeto Admin**, porque corre dentro de la subida. Se copia
  entero.

> **Este delta no estaba en el proposal.** Lo encontró el barrido de `gestionar_fuentes_propias`
> sobre `openspec/specs/`: el requirement manda que un Miembro con esa clave **pueda** sobrescribir,
> y la decisión 3 del usuario lo vuelve falso. Sin este bloque quedaba un MUST colgado que contradice
> a `api-endpoints §multipart-upload-manual-source`.

El slug **NO se renombra** —ya estaba declarado viejo—: lo cita el docstring de
`test_cross_source_type_conflict_offers_suffix_only` y `test_upload_source_endpoint.py:707`.

## MODIFIED Requirements

### Requirement: overwrite-mismo-tipo-y-tier-write

La sobrescritura MUST rechazarse (degradando a solo-sufijo) cuando el `source_type` entrante
difiere del `source_type` almacenado de la fuente en conflicto. La sobrescritura MUST autorizarse
con el control de **sujeto Admin** —el mismo gate que la subida, porque el overwrite corre dentro de
`upload_source` (`api/routers/sources.py`, rama `is_overwrite`)— y **MUST NOT** ser alcanzable por un
sujeto Área+Nivel, tenga o no `gestionar_fuentes_propias`. El borrado también exige el sujeto Admin,
así que subir, sobrescribir y borrar quedan bajo el mismo sujeto.
(Previously: *"MUST autorizarse con `require("gestionar_fuentes_propias")` —el mismo gate que
crear/subir— y MUST NOT exigir el sujeto Admin, que es el gate de `delete_source`"*, con la
mitigación de que sobrescribir volvía el contenido anterior inalcanzable **para un Miembro**. El
contraste permiso-nombrado vs. sujeto-Admin desaparece: ahora las tres operaciones son del Admin.)

La mitigación sigue valiendo para el Admin: los chunks viejos quedan sólo soft-deleteados (nunca
`DELETE FROM chunks`) y el objeto S3 original se conserva (versionado de bucket).

#### Scenario: el Admin puede confirmar overwrite

- GIVEN el sujeto Admin con la colección en su conjunto resuelto
- WHEN confirma sobrescritura sobre una fuente `manual` existente
- THEN la solicitud se acepta (201)
- _Verificación pytest:_ `test_upload_source_overwrite_confirmation_reuses_existing_source_id` —
  **EXISTENTE**; MUST usar el sujeto Admin

#### Scenario: un Miembro con `gestionar_fuentes_propias` no puede sobrescribir ni borrar

- GIVEN un sujeto Área+Nivel que tiene `gestionar_fuentes_propias` y **no** es el sujeto Admin
- WHEN confirma sobrescritura sobre una fuente `manual`, y por separado intenta borrarla
- THEN las dos solicitudes responden 403, y la fuente queda intacta
- _Verificación pytest:_ `test_a_member_with_gestionar_fuentes_propias_can_neither_overwrite_nor_delete`
  (`tests/integration/test_upload_source_endpoint.py`) — **renombrado y con conducta invertida** desde
  `test_a_member_with_gestionar_fuentes_propias_overwrites_but_cannot_delete`, que afirmaba 201 en el
  overwrite. MUST declarar el sujeto con la clave concedida: sin ella el 403 no distingue el gate nuevo
  del viejo
  (Previously: *"un Miembro con `gestionar_fuentes_propias` puede confirmar overwrite sin ser Admin —
  la solicitud se acepta (no 403)"*.)
