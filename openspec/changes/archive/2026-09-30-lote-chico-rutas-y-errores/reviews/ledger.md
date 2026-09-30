# Ledger congelado — lote-chico-rutas-y-errores

- Operación: `review/start(e174974..1c62e2e)`; carril Chico, una lente (`review-reliability`), Opus 5.5, effort `high`.
- El riesgo dominante es de comportamiento y contratos. La unidad U5 destapa los errores de Drive con un manejador dedicado y deja sin tocar `_http_exception_handler`, así que no hay cambio de chokepoint y no corresponde 4R.
- Hubo una transacción de corrección (`1c62e2e..537ae2a`), que además pliega la rama `fix/vincular-carpeta-mensaje-de-duplicado`: nunca había llegado a `dev`. Después corrió un validador acotado.
- No es un receipt: los lineages de este repo nunca pasan de la génesis.

## Resultado

**1 BLOCKER, determinístico: corregido y verificado.**

| id | severidad | ubicación | claim | evidencia | estado |
|---|---|---|---|---|---|
| RELIABILITY-001 | BLOCKER | `apps/frontend/components/organisms/AreaDetail.tsx` (`handleLinkFolder`) | El contenedor atrapaba todo rechazo del PUT de carpeta y lo relanzaba como un `Error` genérico. Así se perdían `status`, `problem.type`, `problem.code` y `timeout`, y ningún texto del mapeo llegaba al usuario. Ante un timeout se le decía que el vínculo falló cuando pudo haberse guardado. Los tests del modal inyectaban el rechazo directamente en la prop y no pasaban por el contenedor | deterministic (verificado por el orquestador en la línea) | fixed → verified |

El validador acotado aprobó la corrección y no agregó filas.

## Corrección

- `4e2739a`: merge de `fix/vincular-carpeta-mensaje-de-duplicado`. Hubo conflictos en `error_handlers.py`, `routers/areas.py` y `test_rfc7807_handlers.py`, y se conservaron las dos conductas.
- `c31d17b`: `handleLinkFolder` relanza el rechazo original, y el mapeo queda en un solo módulo, `lib/areas/driveLinkErrors.ts`. El orden es: timeout, luego `drive-folder-already-linked`, luego `drive-link-rejected` con su `code`, y por último el texto de respaldo. `folderLinkErrors.ts` se borró y sus tests se movieron sin cambiar de nombre. Hay 7 tests de contenedor que pasan por el `useLinkFolder` real.
- Se retiró `test_drive_link_error_409_says_the_folder_is_linked_elsewhere` junto con su texto: mapeaba el 409 por `status` y sugería desvincular, y las dos cosas las prohíbe el requirement base `put-carpetas-rechaza-una-carpeta-de-drive-ya-vinculada`.
- 4 mutantes, todos muertos: el wrap reintroducido, la rama already-linked, la rama `code` y la rama timeout.

## Costo

| operación | wall clock | tokens |
|---|---|---|
| lente de confiabilidad | 4,9 min | 199.771 |
| corrección + merge | 12,7 min | 165.984 |
| validador acotado (en paralelo con la suite del backend) | 1,9 min | 118.288 |
