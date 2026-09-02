# ADR-033 — Frontera arquitectónica del frontend: atomic design + lib/api + lib/auth + ESLint no-restricted-imports + useCan

| Campo | Valor |
|-------|-------|
| ID | ADR-033 |
| Fecha | 2026-06-07 |
| Autores | Equipo Mobeats |
| Enmendado por | `identity-authz-and-areas` / ADR-038 (2026-08-24) — SÓLO la **fuente de datos** de `useCan` (los roles salieron del JWT y llegan de `GET /me`) y la premisa de la alternativa descartada que dependía de eso. La frontera arquitectónica —atomic design, `lib/api`, `lib/auth`, ESLint `no-restricted-imports`, doble defensa RBAC— **sigue vigente**. Ver las notas en §AD-B6-4 y §Alternativas. |

## Estado: Decidido

## Contexto

El backend tiene una frontera hexagonal verificada por `import-linter` (3 contratos). El frontend necesita un análogo: sin ella, cualquier componente podría hacer `fetch` directamente, leer el token, o importar librerías de infraestructura, rompiendo la testabilidad y la separación de responsabilidades. La regla rectora: **los componentes son PURA presentación** (props in, eventos out); **solo `lib/api/` hace HTTP**; **solo `lib/auth/` toca el token**.

## Decisión

### AD-B6-4: Atomic design + separación por capas

```
app/           — App Router (routing, páginas)
components/    — atoms/ molecules/ organisms/ (SOLO presentación)
lib/api/       — TanStack Query hooks + cliente fetch tipado (ÚNICO HTTP)
lib/auth/      — OIDC PKCE + token en memoria (ÚNICO token)
stores/        — Zustand: authStore, projectStore
types/         — tipos del contrato backend (frozen)
```

La analogía con el backend: `lib/api` y `lib/auth` son los "adapters" (tocan IO/HTTP/token); los componentes son el "dominio" puro de UI.

### AD-B6-4: ESLint `no-restricted-imports`

`.eslintrc.json` (o `eslint.config.mjs`) configura:
```json
"no-restricted-imports": ["error", {
  "patterns": [
    { "group": ["@/lib/api/client"], "message": "Componentes no importan client.ts; usá los hooks de lib/api/" },
    { "group": ["@/lib/auth/oidc"], "message": "Componentes no importan oidc.ts; usá useAuth() o lib/auth/useCan()" }
  ]
}]
```

Verificable en CI con `npm run lint` (next lint, que incluye ESLint).

### AD-B6-4: RBAC doble defensa — `useCan` espeja `rbac.py`

`lib/auth/useCan.ts` exporta:
- `canDo(action, projectId, claims): boolean` — función pura testeable sin React
- `useCan(action, projectId): boolean` — hook que lee `authStore.claims`

  > **2026-08-24 (`identity-authz-and-areas` / ADR-038):** la firma y la frontera de arriba
  > **siguen exactas** — `useCan` sigue leyendo `authStore.claims` y `canDo` sigue siendo la
  > función pura testeable. Lo que cambió es **de dónde salen esos `claims`**: antes se
  > decodificaban del JWT; hoy el token de sesión del backend lleva **solamente**
  > `iss/aud/sub/jti/iat/exp` (ADR-038), así que `org_id`/`project_ids`/`roles` **ya no viajan en
  > el token** y `authStore` los hidrata desde `GET /me`
  > (`apps/frontend/stores/authStore.ts:194,301`; `apps/frontend/lib/auth/oidc.ts:90`).
  >
  > La doble defensa NO se debilita: la hidratación ocurre **una vez** al establecer la sesión,
  > no por chequeo, así que cada `useCan` sigue siendo O(1) sin red — y el backend sigue siendo
  > la autoridad (403 si se saltea la UI), que es lo que esta sección decide.

Mapeo rol→permisos idéntico a `application/services/rbac.py`:
- `org_admin`: READ + WRITE + DELETE + ADMIN
- `project_manager`: READ + WRITE + DELETE
- `analyst`, `qa`: READ + WRITE
- `viewer`: READ
- ausente/none: sin permisos

El backend sigue siendo la autoridad (403 si se saltea la UI); la UI solo oculta/deshabilita controles.

### AD-B6-5: `types/api.ts` espeja contratos Pydantic frozen

Los tipos TS en `types/api.ts` (QueryRequest/Response, CreateSourceRequest/Response, SourceConfig discriminada, Claims, ProblemDetail) se mantienen en sync con los schemas Pydantic frozen del backend. `types/api.test.ts` verifica que los tipos compilan; `types/api.test-types.ts` provee fixtures con las shapes exactas del backend para que el test de typecheck detecte drift.

> **Corrección de precisión (auditoría 2026-09-02):** "`types/api.test.ts` verifica que los tipos
> compilan" **atribuye el trabajo al instrumento equivocado**, y conviene saberlo antes de
> confiar en ese archivo como guarda. `api.test.ts` es una suite de **vitest en runtime**: las
> interfaces de TypeScript se borran al compilar, así que no puede observar si un tipo compila.
> Lo único que comprueba es que el módulo de fixtures importa limpio y que sus **valores**
> literales son los esperados. Su propio encabezado lo dice: *"The REAL type safety is enforced
> by tsc (npm run typecheck)"*.
>
> Quién hace el trabajo de verdad: **`npm run typecheck` (`tsc --noEmit`) sobre
> `types/api.test-types.ts`** — y esa mitad de la frase SÍ es correcta como está escrita. El
> requirement no queda sin verificar; queda verificado por el typecheck, no por el test.

## Consecuencias

- `npm run lint` actúa como gate de la frontera en CI: falla si un componente importa `client.ts` o `oidc.ts` directamente.
- Los organisms conectados (e.g., `ChatPanel`, `CreateSourceForm`) pueden importar hooks de `lib/api/` — son la excepción explícita al "componente puro" (conectan la presentación al estado/HTTP).
- El mapeo de permisos en `useCan` es un duplicado deliberado de `rbac.py`. Si el backend cambia el mapeo, el frontend debe actualizarse. Esta duplicación es intencional (doble defensa); la fuente de verdad es el backend.
- Los tipos en `types/api.ts` deben actualizarse cuando los schemas Pydantic cambien. El test de typecheck detecta drift pero no lo corrige automáticamente.

## Alternativas descartadas

- **Sin frontera explícita**: los componentes harían `fetch` directamente. Testear requeriría mockear `fetch` en cada test de componente. La separación `lib/api/` permite mockear solo los hooks TanStack Query.
- **OpenAPI codegen**: generación automática de tipos desde el OpenAPI del backend. Más robusto a largo plazo pero requiere infraestructura de CI adicional. Para el MVP, los tipos manuales con test de typecheck son suficientes.
- **Permisos del backend vía API call**: consultar `/permissions` en cada interacción. Añade latencia y complejidad. Los JWT claims ya contienen el rol; derivar los permisos en `useCan` es O(1) sin red.

  > **2026-08-24 (ADR-038) — la PREMISA de este descarte ya no es cierta.** Se conserva sin
  > editar porque es el registro de por qué se descartó en su momento. "Los JWT claims ya
  > contienen el rol" **era** verdad con Keycloak; con el token de sesión del backend **es
  > falsa**: el token no lleva autorización (requirement
  > `el-token-de-sesion-no-lleva-autorizacion`).
  >
  > Ojo con la lectura fácil de que "se adoptó la alternativa descartada": **no exactamente.**
  > Lo que se descartaba acá era consultar al backend **en cada interacción**, y eso sigue
  > descartado. Los permisos llegan en **una** llamada (`GET /me`) al establecer la sesión, se
  > guardan en `authStore.claims`, y cada chequeo de `useCan` sigue siendo O(1) sin red. La
  > conclusión de esta línea sobrevive; el argumento que la sostenía cambió de "el rol ya viene
  > en el token" a "el rol se hidrata una sola vez desde el backend".
