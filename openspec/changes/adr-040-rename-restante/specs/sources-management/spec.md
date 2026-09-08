# Delta for sources-management

> Mismo aviso que en `api-endpoints`: sustitución mecánica de `/projects/{project_id}/...` por
> `/collections/{collection_id}/...` en cada GIVEN/WHEN citado abajo. `project_identifier`/`api_url`
> del conector `openproject` (`OpenProjectConfig`) MUST NOT tocarse — comparten subcadena léxica con
> "project" pero nombran otra cosa (ADR-040, alcance explícito).

## MODIFIED Requirements

### Requirement: use-create-source-mutation-http

`useCreateSource` MUST ser un hook de TanStack Query (`useMutation`) en `lib/api/useCreateSource.ts`.
MUST disparar `POST /collections/{collection_id}/sources` con body `{ name, config }`. MUST adjuntar
`Authorization: Bearer {token}` vía `lib/api/client.ts`. MUST retornar `CreateSourceResponse` en
201; relanzar `ApiError` en 422/otro error.

El `collection_id` MUST ser un parámetro del hook o de `mutate` — MUST NOT derivarse de ningún lugar
que no sea el contexto de colección activa pasado explícitamente.
(Previously: `project_id`, `POST /projects/{project_id}/sources`.)

#### Scenario: useCreateSource llama a POST /collections/{collection_id}/sources con el body correcto

- **GIVEN** `client.ts` mockeado para retornar `{ source_id: "s-1", job_id: "j-1", status: "queued" }` 201
- **WHEN** se llama `mutate({ collection_id: "col-1", name: "Mi fuente", config: { type: "manual", filename: "doc.pdf", content_type: "application/pdf" } })`
- **THEN** `client.ts` es llamado con `POST /collections/col-1/sources` y el body correspondiente
- _Verificación vitest:_ `test_use_create_source_posts_to_correct_endpoint_with_body` — payload de
  entrada **a actualizar** en tasks (usaba `project_id`)

#### Scenario: useCreateSource propaga ApiError cuando el backend responde 422

- **GIVEN** `client.ts` mockeado con RFC 7807 422
- **WHEN** falla la mutación
- **THEN** `onError` recibe `ApiError` con `status === 422`
- _Verificación vitest:_ `test_use_create_source_propagates_api_error_on_422`

---

### Requirement: orden-de-columna-solo-donde-ordenar-significa-algo

`GET /collections/{collection_id}/sources` devuelve `ORDER BY s.created_at DESC` (`_LIST_SOURCES_SQL`).
El ciclo de sort del `<th>` es de tres estados (asc → desc → sin orden), y "sin orden" MUST ser
alcanzable porque es el único que reproduce el orden de fetch — `SourceSummary` no lleva
`created_at`, así que el cliente no puede reconstruirlo ordenando por ninguna columna visible.
(Previously: ruta `GET /projects/{project_id}/sources`.)

(Sin scenario nuevo: el comportamiento de sort no cambia, solo la ruta citada en la justificación.)

---

## Notas para tasks

- El bloque MODIFIED de `orden-de-columna-solo-donde-ordenar-significa-algo` arriba es un RESUMEN,
  no la copia íntegra que exige el flujo estándar de MODIFIED (el requirement real tiene 3
  escenarios adicionales de sort/filter que no citan la ruta y no cambian). En apply/archive, copiar
  el bloque COMPLETO de `openspec/specs/sources-management/spec.md:971-1041` y aplicar sólo la
  sustitución de ruta — no reemplazar el requirement por este resumen.

- La sección no-normativa "Nota de testing — heredada de `bloque-6-frontend`" (línea 143) menciona
  `POST /projects/{project_id}/sources` en prosa descriptiva, no en un requirement. Se actualiza
  mecánicamente en apply junto con el resto de citas de ruta; no genera un delta MODIFIED propio
  porque no es normativa.
- Línea 1466 de este archivo ("5. `project_id` en la URL") es una nota de reconciliación histórica
  ya cerrada — no se toca.
